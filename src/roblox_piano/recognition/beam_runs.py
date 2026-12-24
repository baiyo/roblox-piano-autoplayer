#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from roblox_piano.recognition.notation import Event

SAME_COLUMN_WIDTH = 0.5
LARGEST_REST_GAP = 4.0
LARGEST_REST_STEPS = 2.2
LARGEST_LEADING_RESTS = 2


@dataclass(frozen=True)
class BeamRun:
    """Notes that follow each other: one beam across any staves, with the rests inside it."""

    columns: tuple[tuple[Event, ...], ...]
    leading_rests: tuple[Event, ...] = ()
    trailing_rest: Event | None = None

    @property
    def x(self) -> float:
        return self.columns[0][0].x

    @property
    def events(self) -> tuple[Event, ...]:
        return tuple(event for column in self.columns for event in column)

    def with_rests(self, leading: int, has_trailing: bool) -> BeamRun:
        before = self.leading_rests[len(self.leading_rests) - leading :] if leading else ()
        after = (self.trailing_rest,) if has_trailing and self.trailing_rest is not None else ()
        return BeamRun(
            (
                *((rest,) for rest in before),
                *self.columns,
                *((rest,) for rest in after),
            )
        )


def connect_beams(events: Sequence[Event]) -> list[list[Event]]:
    groups: list[tuple[set[int], list[Event]]] = []
    for event in sorted(events, key=lambda item: item.x):
        joined = [group for group in groups if group[0] & event.beams]
        groups = [group for group in groups if not group[0] & event.beams]
        beams = set(event.beams).union(*(group[0] for group in joined))
        members = [member for group in joined for member in group[1]] + [event]
        groups.append((beams, members))
    return [members for _, members in groups]


def find_beam_runs(events: Sequence[Event], space: float) -> list[BeamRun]:
    rests = [event for event in events if not event.heads and not event.fills_measure]
    groups = connect_beams([event for event in events if event.heads])
    beamed = _join_interrupted([group for group in groups if len(group) > 1])
    taken: set[int] = set()
    runs: list[BeamRun] = []
    for group in sorted(beamed, key=lambda item: item[0].x):
        inner = [rest for rest in rests if id(rest) not in taken and _is_inside(rest, group)]
        taken.update(id(rest) for rest in inner)
        members = sorted([*group, *inner], key=lambda event: event.x)
        runs.append(BeamRun(_columns(members, space)))
    single = [event for group in groups if len(group) == 1 for event in group]
    others = [event for run in runs for event in run.events] + single
    completed: list[BeamRun] = []
    for run in runs:
        free_rests = [rest for rest in rests if id(rest) not in taken]
        completed.append(
            BeamRun(
                run.columns,
                _leading_rests(run, free_rests, others, space),
                _trailing_rest(run, free_rests, others),
            )
        )
    alone = [BeamRun(((event,),)) for event in [*single, *rests] if id(event) not in taken]
    return sorted([*completed, *alone], key=lambda run: (run.x, -len(run.columns)))


def _join_interrupted(groups: Sequence[list[Event]]) -> list[list[Event]]:
    """Join a run whose beam turns to the other side of the staff for a few notes."""
    joined: list[list[Event]] = []
    for group in sorted(groups, key=lambda item: item[0].x - item[-1].x):
        host = next((other for other in joined if _fills_gap(group, other)), None)
        if host is None:
            joined.append(list(group))
        else:
            host.extend(group)
            host.sort(key=lambda event: event.x)
    return joined


def _fills_gap(group: Sequence[Event], other: Sequence[Event]) -> bool:
    before = [event for event in other if event.x < group[0].x]
    after = [event for event in other if event.x >= group[0].x]
    if not before or not after or after[0].x <= group[-1].x:
        return False
    neighbours = (before[-1], *group, after[0])
    return len({(event.staff, event.duration) for event in neighbours}) == 1 and any(
        event.stem is not before[-1].stem for event in group
    )


def _is_inside(rest: Event, group: Sequence[Event]) -> bool:
    if not group[0].x < rest.x < group[-1].x:
        return False
    before = max((event for event in group if event.x < rest.x), key=lambda event: event.x)
    after = min((event for event in group if event.x > rest.x), key=lambda event: event.x)
    return rest.staff in {before.staff, after.staff} and rest.duration in {
        before.duration,
        after.duration,
    }


def _leading_rests(
    run: BeamRun,
    rests: Sequence[Event],
    others: Sequence[Event],
    space: float,
) -> tuple[Event, ...]:
    found: list[Event] = []
    first = run.columns[0][0]
    step = (run.columns[-1][0].x - first.x) / max(len(run.columns) - 1, 1)
    reach = max(LARGEST_REST_GAP * space, LARGEST_REST_STEPS * step)
    while len(found) < LARGEST_LEADING_RESTS:
        nearest = max(
            (rest for rest in rests if rest.staff == first.staff and rest.x < first.x),
            key=lambda rest: rest.x,
            default=None,
        )
        if nearest is None or first.x - nearest.x > reach:
            break
        if any(
            other.staff == first.staff and nearest.x + space < other.x < first.x - space
            for other in others
        ):
            break
        found.insert(0, nearest)
        first = nearest
    return tuple(found)


def _trailing_rest(
    run: BeamRun,
    rests: Sequence[Event],
    others: Sequence[Event],
) -> Event | None:
    last = run.columns[-1][0]
    following = min(
        (event for event in [*rests, *others] if event.staff == last.staff and event.x > last.x),
        key=lambda event: event.x,
        default=None,
    )
    is_same_step = (
        following is not None and not following.heads and following.duration == last.duration
    )
    return following if is_same_step else None


def _columns(members: Sequence[Event], space: float) -> tuple[tuple[Event, ...], ...]:
    columns: list[list[Event]] = []
    for event in members:
        if columns and event.x - columns[-1][0].x < SAME_COLUMN_WIDTH * space:
            columns[-1].append(event)
        else:
            columns.append([event])
    return tuple(tuple(column) for column in columns)
