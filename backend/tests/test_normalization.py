"""Stage 5: skills are normalised without confusing look-alike names."""

import pytest

from careerproof.pipeline.normalization import get_lexicon


def ids(text):
    lx = get_lexicon()
    return [m.skill_id for m in lx.find_technical(text)]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("JS, ES6 and Node.js", ["javascript", "javascript", "nodejs"]),
        ("ReactJS and React Native", ["react", "react_native"]),
        ("Languages: C, C++, C#", ["c", "cpp", "csharp"]),
        ("Java and JavaScript", ["java", "javascript"]),
        ("Postgres and PostgreSQL", ["postgresql", "postgresql"]),
        ("scikit-learn, sklearn", ["scikit_learn", "scikit_learn"]),
        ("OOPs concepts", ["oop"]),
        ("MS Excel with pivot tables", ["excel", "excel"]),
    ],
)
def test_aliases_map_to_one_canonical_skill(text, expected):
    assert ids(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "I excel in teamwork",
        "Spring 2024 semester",
        "the rest of the team",
        "Built an LED matrix display",
        "Three.js scene",
    ],
)
def test_ordinary_words_are_not_skills(text):
    assert "excel" not in ids(text)
    assert "spring_boot" not in ids(text)
    assert "rest_api" not in ids(text)
    assert "javascript" not in ids(text)


def test_implied_and_related_relations_are_kept_apart():
    lx = get_lexicon()
    assert "python" in lx.get("django").implies
    assert "postgresql" in lx.get("mysql").related
    assert "postgresql" not in lx.get("mysql").implies
    assert "react" not in lx.get("react_native").implies  # related, not the same


def test_fuzzy_matching_only_catches_near_misspellings():
    lx = get_lexicon()
    text = "Pyhton, Javscript, Gti"
    fuzzy = {m.text: m.skill_id for m in lx.fuzzy_list_matches(text, lx.find_technical(text))}
    assert fuzzy == {"Pyhton": "python", "Javscript": "javascript"}


def test_soft_skill_phrases_and_activity_cues():
    lx = get_lexicon()
    assert [m.skill_id for m in lx.find_soft("Ability to work collaboratively in a team")] == ["teamwork"]
    cues = {c.skill_id for c in lx.find_cues("Led a team of 4 and presented the results to the faculty panel")}
    assert {"leadership", "teamwork", "communication", "presentation_skills"} <= cues


def test_lexicon_integrity():
    lx = get_lexicon()
    assert len(lx.skills) > 150
    for skill in lx.skills.values():
        assert skill.id not in skill.implies
        assert not (skill.implies & skill.related)
