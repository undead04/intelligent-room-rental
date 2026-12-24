from typing import Optional
from enum import Enum
from pydantic import BaseModel, ConfigDict


class RoomTypeResponse(BaseModel):
    id: int
    name: Optional[str] = None
    code: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


RoomTypeReference = RoomTypeResponse


class RoomType(str, Enum):
    """Phân loại phòng trọ cơ bản."""
    def __str__(self) -> str:
        return str(self.value)

    ROOM = "ROOM"
    STUDIO = "STUDIO"
    APARTMENT = "APARTMENT"
    SLEEPBOX = "SLEEPBOX"
    WHOLE_HOUSE = "WHOLE_HOUSE"


ROOM_TYPE_CODE_TO_ID: dict[str, int] = {
    RoomType.ROOM.value: 1,
    RoomType.STUDIO.value: 2,
    RoomType.APARTMENT.value: 3,
    RoomType.SLEEPBOX.value: 4,
    RoomType.WHOLE_HOUSE.value: 5,
}

ROOM_TYPE_ID_TO_CODE: dict[int, str] = {
    1: RoomType.ROOM.value,
    2: RoomType.STUDIO.value,
    3: RoomType.APARTMENT.value,
    4: RoomType.SLEEPBOX.value,
    5: RoomType.WHOLE_HOUSE.value,
}
