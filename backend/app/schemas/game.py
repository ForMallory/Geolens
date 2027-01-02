"""Explicit API contracts. Complex model outputs remain JSON objects with the dataset schema."""
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

class StartRequest(StrictRequest):
    question_count: int | None = Field(default=None, ge=1, le=50)

class QuestionRequest(StrictRequest):
    question_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")
    request_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")

class TargetRequest(QuestionRequest):
    target_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")

class SubmitRequest(QuestionRequest):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

class NextRequest(StrictRequest):
    question_id: str | None = Field(default=None, min_length=1,max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")
    request_id: str | None = Field(default=None, min_length=1,max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")

class SessionState(BaseModel):
    session_id: str
    question_index: int
    total_questions: int
    total_score: int
    remaining_ep: int
    status: Literal["playing", "review", "finished"]
    question_id: str
    created_at: str
    expires_at: str

class CreatedSession(SessionState):
    token: str

class ImageAsset(BaseModel):
    url: str
    width: int
    height: int

class InteractiveTarget(BaseModel):
    region_type: str | None = None
    match_status: str | None = None
    target_id: str
    geometry_type: str
    bbox: list[float] | None = None
    polygon: list[list[float]] | None = None
    polygons: list[list[list[float]]] | None = None
    mask_runs: list[int] | None = None
    area_pixels: int | None = None
    inspect_available: bool
    match_available: bool
    priority: int | float | None = None

class QuestionView(BaseModel):
    dataset_revision: str | None = None
    match_status_counts: dict[str,int] = Field(default_factory=dict)
    schema_version: str
    question_id: str
    image: ImageAsset
    remaining_ep: int
    interactive_targets: list[InteractiveTarget]
    terrain_available: bool
    data_mode: str
    notice: str
    image_credit: dict[str,str] = Field(default_factory=dict)

class UnlockResponse(BaseModel):
    charged_ep: int
    remaining_ep: int
    unlocked: dict[str, Any]

class ToolUsage(BaseModel):
    tool: Literal["inspect","match","terrain"]
    target_id: str | None
    charged_ep: int
    created_at: str

class UnlockedView(BaseModel):
    inspections: list[dict[str, Any]]
    matches: list[dict[str, Any]]
    terrain: dict[str, Any] | None
    tool_usage: list[ToolUsage]
    remaining_ep: int

class Position(BaseModel):
    latitude: float
    longitude: float
    label: str | None = None

class ScoreView(BaseModel):
    question_id: str
    player_position: Position
    true_position: Position
    distance_km: float
    location_score: int
    ep_bonus: int
    total_score: int
    cumulative_score: int
    remaining_ep: int
    review_available: bool = True

class ReviewView(BaseModel):
    review_variants: dict[str,str] = Field(default_factory=dict)
    question: QuestionView
    score: ScoreView | None
    inspections: list[dict[str, Any]]
    matches: list[dict[str, Any]]
    terrain: dict[str, Any] | None
    annotations: dict[str, Any]
    tool_usage: list[ToolUsage]
    explanation: str
    provenance: Any
    technical_effects: list[dict[str, Any]] = Field(default_factory=list)

class TutorialView(ReviewView):
    answer: dict[str, Any]
    free: bool = True

class SummaryView(BaseModel):
    session_id: str
    status: str
    total_score: int
    average_error_km: float | None
    results: list[ScoreView]
    tool_stats: dict[str, int]
    remaining_ep_total: int

class MapConfig(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: str
    notice: str
    layers: dict[str,str]

class HealthView(BaseModel):
    status: Literal["ok","not_ready"]
    schema_version: str
    game_questions: int
    tutorial_available: bool

class LeaderboardEntry(BaseModel):
    rank: int
    total_score: int
    average_error_km: float
    completed_at: str

class LeaderboardView(BaseModel):
    entries: list[LeaderboardEntry]
    max_score: int = 5000
    question_count: int = 5
