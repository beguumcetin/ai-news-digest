from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Article:
    source: str
    title: str
    url: str
    published: datetime
    snippet: str = ""
    # Filled in by the LLM stage
    category: str = ""
    importance: int = 0
    title_tr: str = ""
    summary_tr: str = ""
    related_sources: list[str] = field(default_factory=list)
