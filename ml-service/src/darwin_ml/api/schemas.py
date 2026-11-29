from typing import Literal

from pydantic import BaseModel, Field


class AssistantHistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1000)


class AssistantListingContext(BaseModel):
    id: int
    title: str = Field(max_length=255)
    address: str = Field(max_length=500)
    description: str = Field(max_length=500)
    room_categories: list[str] = Field(default_factory=list, max_length=7)
    room_counts: dict[str, int] = Field(default_factory=dict)
    latitude: str | None = None
    longitude: str | None = None


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[AssistantHistoryMessage] = Field(
        default_factory=list,
        max_length=8,
    )
    listings: list[AssistantListingContext] = Field(
        default_factory=list,
        max_length=6,
    )


class AssistantChatResponse(BaseModel):
    reply: str


class RoomDescriptionResponse(BaseModel):
    room_category: str
    room_confidence: float
    visual_caption: str
    description: str
    requires_review: bool
