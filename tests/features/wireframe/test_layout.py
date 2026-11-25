from src.features.wireframe.domain_models.wireframe import (
    NavigationFlowBase,
    UIScreenBase,
)
from src.features.wireframe.services.layout import build_flow_diagram
from src.features.wireframe.structured_output import WireframeSkeletonSpec


def _screen(
    screen_id: str, name: str = "Screen", purpose: str = "other"
) -> UIScreenBase:
    return UIScreenBase(
        id=screen_id,
        name=name,
        description="A screen.",
        route=f"/{screen_id.lower()}",
        purpose=purpose,
        section_id="SEC-1",
        is_public=True,
    )


def _flow(
    flow_id: str, source: str, target: str, is_primary: bool = True
) -> NavigationFlowBase:
    return NavigationFlowBase(
        id=flow_id,
        from_screen=source,
        to_screen=target,
        trigger="navigation",
        trigger_label="Continue",
        is_primary=is_primary,
    )


def _skeleton(screens: list, flows: list) -> WireframeSkeletonSpec:
    return WireframeSkeletonSpec(app_name="Test app", screens=screens, flows=flows)


def _ranks(diagram) -> dict[str, int]:
    return {node.screen_id: node.rank for node in diagram.nodes}


def _sample_skeleton() -> WireframeSkeletonSpec:
    """A skeleton exercising a hub, a back edge, a self-loop, and an orphan."""
    return _skeleton(
        [
            _screen("SCR-001", "Sign in", "auth"),
            _screen("SCR-002", "Home", "home"),
            _screen("SCR-003", "Catalogue", "search"),
            _screen("SCR-004", "Product detail", "detail"),
            _screen("SCR-005", "Profile", "profile"),
            _screen("SCR-006", "Unreferenced screen", "other"),
        ],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-002", "SCR-003"),
            _flow("FLOW-003", "SCR-002", "SCR-005"),
            _flow("FLOW-004", "SCR-003", "SCR-004"),
            _flow("FLOW-005", "SCR-003", "SCR-003"),
            _flow("FLOW-006", "SCR-004", "SCR-002"),
        ],
    )


def test_linear_flow_assigns_one_column_per_step():
    skeleton = _skeleton(
        [_screen("SCR-001"), _screen("SCR-002"), _screen("SCR-003")],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-002", "SCR-003"),
        ],
    )

    diagram = build_flow_diagram(skeleton)

    assert _ranks(diagram) == {"SCR-001": 0, "SCR-002": 1, "SCR-003": 2}


def test_hub_places_every_exit_in_one_column():
    targets = [f"SCR-{index:03d}" for index in range(2, 7)]
    skeleton = _skeleton(
        [_screen("SCR-001", "Hub", "hub")] + [_screen(target) for target in targets],
        [
            _flow(f"FLOW-{index:03d}", "SCR-001", target)
            for index, target in enumerate(targets, start=1)
        ],
    )

    diagram = build_flow_diagram(skeleton)
    exits = sorted(
        (node for node in diagram.nodes if node.screen_id != "SCR-001"),
        key=lambda node: node.order,
    )

    assert {node.rank for node in exits} == {1}
    assert [node.order for node in exits] == [0, 1, 2, 3, 4]


def test_fully_cyclic_graph_terminates_from_a_chosen_entry():
    # No screen is without an inbound flow, so the entry is picked by purpose.
    skeleton = _skeleton(
        [_screen("SCR-001", "Home", "home"), _screen("SCR-002"), _screen("SCR-003")],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-002", "SCR-003"),
            _flow("FLOW-003", "SCR-003", "SCR-001"),
        ],
    )

    diagram = build_flow_diagram(skeleton)

    assert _ranks(diagram) == {"SCR-001": 0, "SCR-002": 1, "SCR-003": 2}


def test_screen_without_any_flow_is_still_placed():
    skeleton = _skeleton(
        [_screen("SCR-001"), _screen("SCR-002"), _screen("SCR-003")],
        [_flow("FLOW-001", "SCR-001", "SCR-002")],
    )

    diagram = build_flow_diagram(skeleton)

    assert "SCR-003" in _ranks(diagram)


def test_flows_referencing_unknown_screens_are_skipped():
    skeleton = _skeleton(
        [_screen("SCR-001")],
        [_flow("FLOW-001", "SCR-001", "SCR-999")],
    )

    diagram = build_flow_diagram(skeleton)

    assert diagram.edges == []
    assert len(diagram.nodes) == 1


def test_empty_skeleton_produces_a_minimal_canvas():
    diagram = build_flow_diagram(WireframeSkeletonSpec(app_name="Empty app"))

    assert diagram.nodes == []
    assert diagram.edges == []
    assert diagram.canvas.width > 0
    assert diagram.canvas.height > 0


def test_long_screen_name_is_truncated_to_its_card():
    long_name = "A screen whose name is far too long to fit inside one card"
    skeleton = _skeleton([_screen("SCR-001", long_name)], [])

    node = build_flow_diagram(skeleton).nodes[0]

    assert node.title != long_name
    assert node.title.endswith("…")


def test_self_loops_are_left_out_of_the_diagram():
    # Staying on the same screen is an interaction within it, not navigation.
    skeleton = _skeleton(
        [_screen("SCR-001"), _screen("SCR-002")],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-002", "SCR-002"),
        ],
    )

    diagram = build_flow_diagram(skeleton)

    assert [edge.flow_id for edge in diagram.edges] == ["FLOW-001"]


def test_primary_flows_point_forward_despite_a_shortcut():
    # Home -> Cart reaches the cart sooner, but must not turn the main journey's
    # Detail -> Cart step into a backward connector.
    skeleton = _skeleton(
        [
            _screen("SCR-001", "Home", "home"),
            _screen("SCR-002", "Catalogue", "search"),
            _screen("SCR-003", "Detail", "detail"),
            _screen("SCR-004", "Cart"),
        ],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-001", "SCR-004", is_primary=False),
            _flow("FLOW-003", "SCR-002", "SCR-003"),
            _flow("FLOW-004", "SCR-003", "SCR-004"),
            _flow("FLOW-005", "SCR-003", "SCR-002"),
        ],
    )

    diagram = build_flow_diagram(skeleton)
    ranks = _ranks(diagram)

    assert ranks == {"SCR-001": 0, "SCR-002": 1, "SCR-003": 2, "SCR-004": 3}
    add_to_cart = next(e for e in diagram.edges if e.flow_id == "FLOW-004")
    assert len(add_to_cart.waypoints) == 2


def test_screens_off_the_spine_follow_their_nearest_source():
    skeleton = _skeleton(
        [
            _screen("SCR-001", "Home", "home"),
            _screen("SCR-002"),
            _screen("SCR-003"),
            _screen("SCR-004", "Account"),
        ],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-002", "SCR-003"),
            _flow("FLOW-003", "SCR-003", "SCR-004", is_primary=False),
            _flow("FLOW-004", "SCR-002", "SCR-004", is_primary=False),
        ],
    )

    diagram = build_flow_diagram(skeleton)

    assert _ranks(diagram)["SCR-004"] == 2


def test_without_primary_flows_screens_follow_their_shortest_path():
    skeleton = _skeleton(
        [_screen("SCR-001", "Home", "home"), _screen("SCR-002"), _screen("SCR-003")],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002", is_primary=False),
            _flow("FLOW-002", "SCR-002", "SCR-003", is_primary=False),
            _flow("FLOW-003", "SCR-001", "SCR-003", is_primary=False),
        ],
    )

    diagram = build_flow_diagram(skeleton)

    assert _ranks(diagram) == {"SCR-001": 0, "SCR-002": 1, "SCR-003": 1}


def test_no_two_screen_cards_overlap():
    diagram = build_flow_diagram(_sample_skeleton())

    for index, first in enumerate(diagram.nodes):
        for second in diagram.nodes[index + 1 :]:
            assert not first.bounds.intersects(second.bounds), (
                f"{first.screen_id} overlaps {second.screen_id}"
            )


def test_every_element_fits_inside_the_canvas():
    diagram = build_flow_diagram(_sample_skeleton())

    assert diagram.canvas.contains(diagram.title_bounds)
    for node in diagram.nodes:
        assert diagram.canvas.contains(node.bounds), node.screen_id
    for edge in diagram.edges:
        for point in edge.waypoints:
            assert 0 <= point.x <= diagram.canvas.right, edge.flow_id
            assert 0 <= point.y <= diagram.canvas.bottom, edge.flow_id
        if edge.label_bounds is not None:
            assert diagram.canvas.contains(edge.label_bounds), edge.flow_id


def test_layout_is_reproducible():
    skeleton = _sample_skeleton()

    first = build_flow_diagram(skeleton)
    second = build_flow_diagram(skeleton)

    assert first.model_dump() == second.model_dump()


def test_backward_connectors_to_one_screen_share_a_lane():
    # Runs that converge on the same screen read as one bus into it, so they do not
    # need a lane each; giving them one each is what inflated the canvas.
    sections = [f"SCR-{index:03d}" for index in range(4, 9)]
    skeleton = _skeleton(
        [_screen("SCR-001"), _screen("SCR-002"), _screen("SCR-003")]
        + [_screen(s) for s in sections],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-002", "SCR-003"),
        ]
        + [_flow(f"FLOW-1{i:02d}", "SCR-003", s) for i, s in enumerate(sections)]
        + [_flow(f"FLOW-2{i:02d}", s, "SCR-002") for i, s in enumerate(sections)],
    )

    diagram = build_flow_diagram(skeleton)
    # A lane-routed connector runs port -> gap -> lane -> lane -> gap -> port, so
    # the third and fourth waypoints carry the lane it was given.
    lanes = {
        point.y
        for edge in diagram.edges
        if edge.flow_id.startswith("FLOW-2")
        for point in edge.waypoints[2:4]
    }

    assert len(lanes) == 1


def test_a_skip_crosses_the_columns_above_every_card():
    skeleton = _skeleton(
        [_screen("SCR-001", "Home", "home"), _screen("SCR-002"), _screen("SCR-003")],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-002", "SCR-003"),
            _flow("FLOW-003", "SCR-001", "SCR-003", is_primary=False),
        ],
    )

    diagram = build_flow_diagram(skeleton)
    skip = next(e for e in diagram.edges if e.flow_id == "FLOW-003")
    lane = skip.waypoints[2].y

    assert skip.waypoints[3].y == lane
    assert all(lane < node.bounds.y for node in diagram.nodes)


def test_a_step_back_stays_within_the_gap_between_its_columns():
    # Going down to the lane under every card would be a long detour for a
    # connector whose two cards face each other across one gap.
    skeleton = _skeleton(
        [_screen("SCR-001", "Home", "home"), _screen("SCR-002")],
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-002", "SCR-001"),
        ],
    )

    diagram = build_flow_diagram(skeleton)
    nodes = {node.screen_id: node.bounds for node in diagram.nodes}
    back = next(e for e in diagram.edges if e.flow_id == "FLOW-002")

    assert all(
        nodes["SCR-001"].right <= point.x <= nodes["SCR-002"].x
        for point in back.waypoints
    )


def test_no_connector_passes_behind_a_card():
    # Cards are painted over connectors, so a segment through one simply vanishes.
    # Columns of several cards are where vertical runs used to go missing.
    screens = [_screen("SCR-001", "Home", "home")] + [
        _screen(f"SCR-{index:03d}") for index in range(2, 10)
    ]
    skeleton = _skeleton(
        screens,
        [
            _flow("FLOW-001", "SCR-001", "SCR-002"),
            _flow("FLOW-002", "SCR-002", "SCR-003"),
            _flow("FLOW-003", "SCR-003", "SCR-004"),
            _flow("FLOW-004", "SCR-004", "SCR-005"),
            # A column of four cards.
            _flow("FLOW-005", "SCR-004", "SCR-006", is_primary=False),
            _flow("FLOW-006", "SCR-004", "SCR-007", is_primary=False),
            _flow("FLOW-007", "SCR-004", "SCR-008", is_primary=False),
            # Skips, backward connectors, step-backs, and a same-column flow.
            _flow("FLOW-008", "SCR-001", "SCR-004", is_primary=False),
            _flow("FLOW-009", "SCR-002", "SCR-007", is_primary=False),
            _flow("FLOW-010", "SCR-008", "SCR-002", is_primary=False),
            _flow("FLOW-011", "SCR-006", "SCR-001", is_primary=False),
            _flow("FLOW-012", "SCR-007", "SCR-004", is_primary=False),
            _flow("FLOW-013", "SCR-005", "SCR-008", is_primary=False),
            _flow("FLOW-014", "SCR-008", "SCR-009", is_primary=False),
            _flow("FLOW-015", "SCR-009", "SCR-003", is_primary=False),
        ],
    )

    diagram = build_flow_diagram(skeleton)

    for edge in diagram.edges:
        for start, end in zip(edge.waypoints, edge.waypoints[1:]):
            steps = max(abs(end.x - start.x), abs(end.y - start.y), 1)
            for step in range(steps + 1):
                x = start.x + (end.x - start.x) * step / steps
                y = start.y + (end.y - start.y) * step / steps
                for node in diagram.nodes:
                    box = node.bounds
                    assert not (box.x < x < box.right and box.y < y < box.bottom), (
                        f"{edge.flow_id} passes behind {node.screen_id}"
                    )


def test_labels_do_not_overlap_each_other():
    diagram = build_flow_diagram(_sample_skeleton())
    labels = [e.label_bounds for e in diagram.edges if e.label_bounds is not None]

    for index, first in enumerate(labels):
        for second in labels[index + 1 :]:
            assert not first.intersects(second)
