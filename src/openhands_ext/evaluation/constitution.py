"""
Constitutional Self-Review

Defines coding principles and reviews code against them.
Like Anthropic's Constitutional AI but for coding.

Principles codified from 35+ years of systems science:
1. Follow the spec EXACTLY — no improvisation
2. Test before code — write tests first, verify they fail
3. No assumptions about input — validate everything
4. Error handling before happy path — handle failures first
5. Every public API must have a docstring
6. No magic numbers — use constants or config
7. Every commit must pass all tests
8. Self-review before commit — check against this constitution
"""


CODING_CONSTITUTION = [
    {
        "id": "SPEC-1",
        "principle": "Follow the spec EXACTLY",
        "description": "No improvisation, no assumptions about what the spec means",
        "check": "Does the output match the spec requirements exactly?",
    },
    {
        "id": "TEST-1",
        "principle": "Test before code",
        "description": "Write tests first, verify they fail, then implement",
        "check": "Are tests written for all public functions?",
    },
    {
        "id": "INPUT-1",
        "principle": "Validate all inputs",
        "description": "No assumptions about input format, type, or validity",
        "check": "Are all function parameters validated at entry?",
    },
    {
        "id": "ERROR-1",
        "principle": "Error handling before happy path",
        "description": "Handle failures first, then success cases",
        "check": "Are error cases handled before the happy path?",
    },
    {
        "id": "DOC-1",
        "principle": "Every public API must have a docstring",
        "description": "Document what, why, not how",
        "check": "Do all public functions have docstrings?",
    },
    {
        "id": "CONST-1",
        "principle": "No magic numbers",
        "description": "Use constants or config for all numeric values",
        "check": "Are all numeric values defined as constants?",
    },
    {
        "id": "TEST-2",
        "principle": "Every commit must pass all tests",
        "description": "No broken code in version control",
        "check": "Do all tests pass?",
    },
    {
        "id": "REVIEW-1",
        "principle": "Self-review before commit",
        "description": "Check against this constitution before committing",
        "check": "Has the code been reviewed against this constitution?",
    },
]


def check_against_constitution(filepath: str, spec: str) -> dict:
    """
    Review a file against the coding constitution.
    
    Args:
        filepath: Path to the file to review
        spec: Original specification for context
    
    Returns:
        Dict with violations, passes, and recommendations
    """
    from pathlib import Path
    
    violations = []
    passes = []
    
    try:
        content = Path(filepath).read_text()
    except (FileNotFoundError, PermissionError) as e:
        return {
            "violations": [f"Cannot read file: {e}"],
            "passes": [],
            "recommendations": ["Fix file access issue before proceeding"],
            "passed": False,
        }
    
    content_lower = content.lower()
    
    # SPEC-1: Follow the spec exactly
    if spec.lower() in content_lower or any(word in content_lower for word in spec.lower().split()[:5]):
        passes.append("SPEC-1: Output appears to match spec")
    else:
        violations.append("SPEC-1: Output may not match spec exactly — verify requirements")
    
    # TEST-1: Test before code
    if "test" in spec.lower():
        test_name = Path(filepath).name
        test_path = Path(filepath).parent / f"test_{test_name}"
        if test_path.exists():
            passes.append("TEST-1: Tests exist for the implementation")
        else:
            violations.append("TEST-1: No test file found — tests should precede code")
    
    # INPUT-1: Validate all inputs
    if "validate" in content_lower or "isinstance" in content_lower or "try:" in content:
        passes.append("INPUT-1: Input validation found")
    else:
        violations.append("INPUT-1: No input validation found — add parameter checks")
    
    # ERROR-1: Error handling before happy path
    if "except" in content_lower:
        passes.append("ERROR-1: Error handling found")
    else:
        violations.append("ERROR-1: No error handling found — add try/except blocks")
    
    # DOC-1: Docstrings on public APIs
    if '"""' in content or "'''" in content:
        passes.append("DOC-1: Docstrings found")
    else:
        violations.append("DOC-1: No docstrings found — add documentation to public APIs")
    
    # CONST-1: No magic numbers
    import re
    magic_numbers = re.findall(r'(?<!["\w])(\d+\.\d+|\d+)(?!["\w])', content)
    # Filter out common constants (0, 1, 2, etc.)
    suspicious = [n for n in magic_numbers if n not in ("0", "1", "2", "0.0", "1.0", "2.0")]
    if not suspicious:
        passes.append("CONST-1: No magic numbers found")
    else:
        violations.append(f"CONST-1: Possible magic numbers found: {set(suspicious)}")
    
    # TEST-2: Tests pass (we can't run them here, but we check existence)
    if "pytest" in content_lower or "unittest" in content_lower or "@pytest" in content:
        passes.append("TEST-2: Test framework detected")
    else:
        violations.append("TEST-2: No test framework detected — add pytest/unittest")
    
    # Compile recommendations
    recommendations = []
    for v in violations:
        principle_id = v.split(":")[0]
        recommendations.append(f"Fix {principle_id} violation before committing")
    
    if not violations:
        recommendations.append("All constitution checks passed — ready for commit")
    
    return {
        "violations": violations,
        "passes": passes,
        "recommendations": recommendations,
        "passed": len(violations) == 0,
    }


def get_constitution() -> list[dict]:
    """Return the full coding constitution."""
    return CODING_CONSTITUTION


def format_constitution() -> str:
    """Return a formatted string of the constitution."""
    lines = ["# CODING CONSTITUTION", ""]
    for item in CODING_CONSTITUTION:
        lines.append(f"## {item['id']}: {item['principle']}")
        lines.append(f"- What: {item['description']}")
        lines.append(f"- Check: {item['check']}")
        lines.append("")
    return "\n".join(lines)


def self_review(
    filepath: str,
    spec: str,
) -> dict:
    """
    Helper function to review code against the constitution.
    
    Args:
        filepath: Path to the file to review
        spec: Original specification
    
    Returns:
        Review result with violations, passes, and recommendations
    """
    return check_against_constitution(filepath, spec)
