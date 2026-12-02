"""Text matching shared by board decisions and Global Discovery digests."""

import re


def text_search_params(query: str) -> dict[str, str | list[str]]:
    phrase = query.strip().lower()
    terms = list(dict.fromkeys(re.findall(r"[^\W_]+", phrase)))
    return {"phrase": phrase, "terms": terms or ([phrase] if phrase else [])}


def text_match_clause(body: str) -> str:
    # Column names are supplied by the fixed queries, and user text is bound.
    return (
        f"WITH DISTINCT d, toLower(coalesce(d.title, '')) AS title_text, "
        f"toLower(coalesce(d.{body}, '')) AS body_text "
        "WHERE all(term IN $terms WHERE title_text CONTAINS term OR body_text CONTAINS term) "
    )


TEXT_MATCH_ORDER = (
    "CASE WHEN title_text = $phrase THEN 3 "
    "WHEN title_text CONTAINS $phrase THEN 2 "
    "WHEN all(term IN $terms WHERE title_text CONTAINS term) THEN 1 "
    "ELSE 0 END"
)
