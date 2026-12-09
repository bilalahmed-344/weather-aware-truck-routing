import math
from dataclasses import dataclass

CELL_DEGREES = 0.5


@dataclass(frozen=True)
class GridCell:
    cell_id: str
    longitude: float
    latitude: float


def cell_for(longitude: float, latitude: float) -> GridCell:
    column = math.floor(longitude / CELL_DEGREES)
    row = math.floor(latitude / CELL_DEGREES)
    return GridCell(
        cell_id=f"{column}:{row}",
        longitude=(column + 0.5) * CELL_DEGREES,
        latitude=(row + 0.5) * CELL_DEGREES,
    )
