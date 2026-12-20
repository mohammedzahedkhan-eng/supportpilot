"""The shape of a ticket's labels, shared by both labeling engines.

Pydantic describes data as a Python class. Claude's structured output is
constrained to this shape, and the rule engine returns the same shape, so
the rest of the project doesn't care which engine produced the labels.

Literal[...] means "exactly one of these values", so nothing can invent a
new category like "Delivery stuff" that would break our reports.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal[
    "shipping", "billing", "subscription", "product_quality",
    "account", "cancellation", "health_safety", "other",
]


class TicketLabels(BaseModel):
    # extra="forbid": the labels may contain ONLY these fields.
    model_config = ConfigDict(extra="forbid")

    category: Category
    sentiment: Literal["positive", "neutral", "negative", "angry"]
    urgency: Literal["urgent", "normal", "low"]
    reason: str = Field(description="One short sentence explaining the labels.")
