"""Excerpt of the triage module of the Detection Hub: the two tools the model gets, the
schema its verdict must pass, and the rule that decides what happens to the alerts.
The prompt, the investigation loop and the log store client are not part of this excerpt."""

TOOLS = [
    {
        "name": "query_logs",
        "description": (
            "Run one read-only LogsQL query on the log store and get the matching events or the result of a "
            "stats pipe. The time range is relative to the start of the alert."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "purpose": {"type": "string", "description": "What this query is meant to find out, in one short sentence."},
                "query": {
                    "type": "string",
                    "description": 'LogsQL, starting with a stream filter, for example {source="auditd"} node:="k8s-w-05"',
                },
                "minutes_before": {
                    "type": "integer",
                    "description": f"Start of the range, minutes before the alert started (0 to {MAX_BEFORE_MINUTES}). Default 30.",
                },
                "minutes_after": {
                    "type": "integer",
                    "description": f"End of the range, minutes after the alert started (0 to {MAX_AFTER_MINUTES}). Default 5.",
                },
                "limit": {"type": "integer", "description": f"Most rows to return (1 to {MAX_ROWS}). Default 20."},
            },
            "required": ["purpose", "query"],
        },
    },
    {
        "name": "submit_verdict",
        "description": "Give the result of the analysis. Call it once, when the analysis is finished.",
        "input_schema": {
            "type": "object",
            "properties": {
                "verdict": {"type": "string", "enum": ["benign", "suspicious", "malicious"]},
                "confidence": {"type": "number", "description": "0 to 1"},
                "summary": {"type": "string", "description": "What happened and why the verdict follows, at most 900 characters."},
                "evidence": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Up to 6 findings from the logs, one sentence each.",
                },
                "tuning_suggestion": {"type": "string", "description": "Empty unless the alert is benign and recurring."},
            },
            "required": ["verdict", "confidence", "summary", "evidence"],
        },
    },
]


class Model(Protocol):
    def message(self, *, model: str, system: str, messages: list[dict], tools: list[dict], tool_choice: dict, max_tokens: int) -> dict: ...


class Logs(Protocol):
    def query(self, query: str, start: datetime, end: datetime, limit: int) -> list[dict[str, object]]: ...


class Verdict(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    verdict: Literal["benign", "suspicious", "malicious"]
    confidence: float = Field(ge=0, le=1)
    summary: str = Field(min_length=1, max_length=2000)
    evidence: list[str] = Field(default_factory=list, max_length=12)
    tuning_suggestion: str = Field(default="", max_length=2000)


class QueryInput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    purpose: str = Field(default="", max_length=500)
    query: str = Field(min_length=1, max_length=2000)
    minutes_before: int = Field(default=30, ge=0, le=MAX_BEFORE_MINUTES)
    minutes_after: int = Field(default=5, ge=0, le=MAX_AFTER_MINUTES)
    limit: int = Field(default=20, ge=1, le=MAX_ROWS)


class TriageError(Exception):
    """The analysis ended without a verdict; the text is safe to show."""


@dataclass
class Result:
    verdict: str
    confidence: float
    summary: str
    evidence: list[str]
    tuning: str
    model: str
    steps: list[dict] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def cost_usd(self) -> float | None:
        return cost(self.model, self.input_tokens, self.output_tokens)


def cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return round((input_tokens * price[0] + output_tokens * price[1]) / 1_000_000, 5)


def highest_severity(alerts: list[Alert]) -> str:
    """Of a burst, the most severe; a severity nobody defined counts as critical."""
    return max((a.severity if a.severity in SEVERITY_ORDER else "critical" for a in alerts), key=SEVERITY_ORDER.__getitem__)


def decide(verdict: str, confidence: float, alerts: list[Alert], autoclose_confidence: float, autoclose_max_severity: str) -> str:
    """What happens to the alerts: "closed" or "escalated". The model has no
    say in this beyond its verdict; anything short of a confident "benign" on
    an alert that may be closed automatically goes to a person."""
    if verdict != "benign" or confidence < autoclose_confidence:
        return "escalated"
    if SEVERITY_ORDER[highest_severity(alerts)] > SEVERITY_ORDER.get(autoclose_max_severity, 0):
        return "escalated"
    return "closed"
