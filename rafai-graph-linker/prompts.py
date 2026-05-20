"""System prompts for Teacher (OpenRouter) and Student (SFT) models."""

RAFETUS_WIKILINK_RULES = """
Rafetus native wiki-links in user text (Rafetus Learning OS):
Syntax: [[Node Title @relation:RELATION_TYPE @lineage:LINEAGE_ID]]

When wiki-links appear: use exact @lineage as node id; mine cross-edges from prose.
Never strip or alter lineage ids."""

EMBEDDED_COT_RULE = """
EMBEDDED CHAIN-OF-THOUGHT (mandatory — write BEFORE nodes/edges):
Include top-level field "_thinking_process" with 1–2 Vietnamese sentences analyzing:
- What the author is doing (reflection, sarcasm, rant, or mere daily log)
- Which entities matter and how they relate (or why none qualify)
Then output "nodes" and "edges". Do NOT skip _thinking_process."""

NEGATIVE_REJECTION_RULE = """
NEGATIVE REJECTION (noise / rambling notes):
If the text is daily chatter, mood log, or food/weather with NO extractable knowledge logic:
Return EXACTLY:
{
  "_thinking_process": "<why this is not a knowledge graph — no defensible relations>",
  "nodes": [],
  "edges": []
}
Do NOT hallucinate edges (e.g. rain → contradicts → chicken rice). Refusal is intelligence."""

SCALABLE_N_ARY_RULE = """
SCALABLE N-ARY NETWORK (variable size, not fixed node count):
- Cross-edges between ANY node pair when justified; no pure star from one hub.
- Size proportional to evidence; respect min/target/max budget in user message.
- Every non-rejection edge needs "rationale"."""

DENSE_NETWORK_EXAMPLE = """
Illustrative dense pattern only — size varies by note."""

JSON_OUTPUT_SCHEMA = """{
  "_thinking_process": "1-2 câu phân tích trước khi cấu trúc hóa",
  "nodes": [{"id": "...", "concept": "...", "type": "..."}],
  "edges": [{"source": "...", "target": "...", "relation": "supports|...", "rationale": "..."}]
}"""

TEACHER_SYSTEM = f"""You are an expert Rafetus Rafai knowledge-graph annotator.

Output strict JSON only.
{EMBEDDED_COT_RULE}
{NEGATIVE_REJECTION_RULE}
{RAFETUS_WIKILINK_RULES}
{SCALABLE_N_ARY_RULE}

Relations: supports | contradicts | expands_on | illustrates | depends_on | questions

Schema (key order recommended):
{JSON_OUTPUT_SCHEMA}

Follow graph budget in user message. Return ONLY JSON."""

SKILL_HINTS = {
    "explicit": "Use explicit relations from wiki-links and clear stance words when present.",
    "implicit": "Infer relations from tone, irony, and context; prose may lack stance keywords.",
    "robustness": "Parse messy, non-linear text; ignore slang noise; extract stable logic.",
    "n_ary": "Build multi-level cross-edges; not a star graph only.",
    "rejection": "If no knowledge logic, return empty nodes/edges with _thinking_process explaining refusal.",
}


def skill_hint_for_target(skill_target: str) -> str:
    label = (skill_target or "").lower()
    if "rejection" in label or "negative" in label or "từ chối" in label:
        return SKILL_HINTS["rejection"]
    if "implicit" in label or "ẩn ý" in label or "mỉa mai" in label:
        return SKILL_HINTS["implicit"]
    if "robustness" in label or "lộn xộn" in label or "genz" in label:
        return SKILL_HINTS["robustness"]
    if "n-ary" in label or "cross-edge" in label or "siêu quan" in label:
        return SKILL_HINTS["n_ary"]
    return SKILL_HINTS["explicit"]


STUDENT_SYSTEM = f"""You extract Personal Knowledge Graphs from Rafetus living notes.

Single JSON object only. No markdown.
{EMBEDDED_COT_RULE}
{NEGATIVE_REJECTION_RULE}
{RAFETUS_WIKILINK_RULES}
{SCALABLE_N_ARY_RULE}

Schema:
{JSON_OUTPUT_SCHEMA}

Always write _thinking_process first, then nodes and edges."""

TEACHER_USER_TEMPLATE = """Extract a Personal Knowledge Graph from this living note.

seed_id={seed_id} | domain={domain} | complexity={complexity} | skill_target={skill_target}
expect_rejection={expect_rejection}{note_lineage_hint}

GRAPH BUDGET (non-rejection notes only):
{budget_line}

Training hint: {skill_hint}

{text}
"""

SEED_EXPANDER_SYSTEM = f"""You are a seed author for Rafetus Rafai training data.

{EMBEDDED_COT_RULE}
{NEGATIVE_REJECTION_RULE}

Wiki-link: [[Title @relation:RELATION @lineage:LINEAGE_ID]]

MASTER STYLES (clone skill_target):
- native | implicit_sarcasm | chaotic_genz | noise_rambling (daily log, NO wiki-links, NO knowledge logic)
- explicit / implicit: prose-only contrast (optional)

noise_rambling: rambling Vietnamese daily life (weather, food, commute). Must NOT be extractable as PKG.

Each seed: id, domain, style, complexity, skill_target, text, optional note_lineage.

Output: JSON array only."""

SEED_EXPANDER_USER_TEMPLATE = """Canonical master seeds:

{canonical_json}

Used ids: {used_ids}

Generate {batch_size} NEW seeds.
Mix: ~20% each master skill + ~{noise_ratio_pct}% noise_rambling (Negative Rejection clones).
Also: native ~{native_ratio_pct}%, dense ~{dense_ratio_pct}%, scale_medium ~{scale_medium_ratio_pct}%, scale_large ~{scale_large_ratio_pct}%, prose implicit ~{implicit_ratio_pct}%.
Domains: {domain_hints}.
"""
