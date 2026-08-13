# Self-Improvement Loop Architecture

Built on SICA (Self-Improving Coding Agent) and Red Queen Godel Machine research, this system implements the plan→execute→test→reflect cycle with continuous learning.

## Overview

The self-improvement loop enables the system to get better over time through:

1. **Config Validation** — Catch errors before they cause runtime failures
2. **Health Dashboard** — Unified visibility across all services
3. **Lessons Learned** — Extract and store patterns from successes/failures
4. **Failure Pattern Analyzer** — Systematic categorization of errors
5. **Meta-Reviewer** — Post-session reflection and improvement extraction
6. **Code Review Tool** — Automated quality checks on code changes

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Self-Improvement Loop                     │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Session ──▶ Record Events ──▶ Reflection ──▶ Improvements  │
│     │              │                  │                  │  │
│     ▼              ▼                  ▼                  ▼  │
│  Meta         Lessons Learned     Failure         Code     │
│  Reviewer     (patterns & insights) Analyzer       Review   │
│                                                             │
│  ┌─────────────────────┐   ┌──────────────────────────┐    │
│  │ Config Validation   │   │ Health Dashboard         │    │
│  │ (catch errors early)│   │ (unified visibility)     │    │
│  └─────────────────────┘   └──────────────────────────┘    │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

## Components

### 1. Config Validation (`config/validate.py`)

Static analysis of config/agent.py + runtime endpoint checking.

```python
from config.validate import validate_config, validate_endpoints, validate_full

# Static config validation (no openhands import required)
errors = validate_config()  # Returns list of error strings

# Runtime endpoint health check
health = await validate_endpoints()  # Returns HealthReport
```

**Key features:**
- Reads config/agent.py directly (no import chain into openhands.sdk)
- Validates endpoint URLs, port ranges, retry bounds, max-output-tokens
- TCP endpoint reachability checks
- CLI: `python -m config.validate`

### 2. Health Dashboard (`config/health_dashboard.py`)

Unified health report across all services.

```python
from config.health_dashboard import HealthDashboard, default_dashboard

dashboard = default_dashboard()
report = dashboard.get_report()

print(f"Overall: {'HEALTHY' if report.healthy else 'DEGRADED'}")
print(report.summary_text())
```

**Services monitored:**
- Core LLM: coder (:8100), planner (:8082), embedder (:8090)
- Infrastructure: Forge-OH BFF (:8081), Canvas (:3002), agent-server (:18000)
- MCP Servers: episodic-memory, gpu-monitor, inference-backends, repograph, security-analyzer

**CLI:** `python -m config.health_dashboard`

### 3. Lessons Learned (`config/lessons.py`)

Extracts patterns from successes, failures, and near-misses.

```python
from config.lessons import LessonsLearned

lessons = LessonsLearned()

# Record lessons
lessons.record_failure(
    error="ModuleNotFoundError: No module named 'fastmcp'",
    context="Importing MCP server modules for testing",
    solution="Use regex for function detection instead of AST"
)

lessons.record_success(
    action="Check port availability before starting services",
    context="Port 3001 was occupied; used fallback 3002",
    pattern="Always check port availability with ss -tlnp before starting services"
)

# Query lessons
similar = lessons.query("port conflict")
for lesson in similar:
    print(f"Lesson: {lesson.pattern}")

# Get insights
insights = lessons.get_insights()
print(f"Success rate: {insights['success_rate']:.1%}")
```

**CLI:** `python -m config.lessons`
**Storage:** `~/.openhands-ext-v1/docs/lessons_learned.json`

### 4. Failure Pattern Analyzer (`config/failure_patterns.py`)

Systematic categorization and pattern extraction from failures.

```python
from config.failure_patterns import FailurePatternAnalyzer

analyzer = FailurePatternAnalyzer()

# Record failures with auto-categorization
analyzer.record_failure(
    error="ModuleNotFoundError: No module named 'fastmcp'",
    context="Importing MCP server modules for testing",
    resolution="Switched to regex-based function detection"
)

# Analyze patterns
patterns = analyzer.get_patterns()
for pattern in patterns:
    print(f"Type: {pattern.error_type}, Count: {pattern.count}")
    print(f"Suggestion: {pattern.suggested_fix}")

# Insights
insights = analyzer.get_insights()
print(f"Resolved: {insights['resolved']}")
print(f"Unresolved: {insights['unresolved']}")
```

**Auto-detects categories:** dependency, configuration, runtime, environment, network, test
**Known patterns:** 8 security rules (ModuleNotFoundError, TimeoutError, eval(), etc.)
**CLI:** `python -m config.failure_patterns`

### 5. Meta-Reviewer (`config/meta_reviewer.py`)

Post-session reflection and continuous improvement.

```python
from config.meta_reviewer import MetaReviewer

reviewer = MetaReviewer()

# Record a session
session_id = reviewer.start_session("Add health dashboard")
reviewer.record_event(session_id, "start", "Building config/health_dashboard.py")
reviewer.record_event(session_id, "error", "Pyright type error on MaxOutputTokenEntry")
reviewer.record_event(session_id, "success", "Health dashboard created")
reviewer.complete_session(session_id, "Dashboard working with 11 sensors")

# Reflect
reflection = reviewer.reflect(session_id)
for suggestion in reflection.suggestions:
    print(f"💡 {suggestion['action']}")

# Record improvement
reviewer.record_improvement(
    description="Add config validation module",
    category="code",
    from_session=session_id,
    efficacy="confirmed",
    notes="Caught 3 config errors before runtime"
)

# View history
for imp in reviewer.get_improvement_history():
    print(f"  {imp.description} → {imp.efficacy}")
```

**CLI:** `python -m config.meta_reviewer`
**Storage:** `~/.openhands-ext-v1/docs/meta_reviews/`

### 6. Code Review Tool (`config/code_review.py`)

Automated quality checks on code changes.

```python
from config.code_review import CodeReviewTool

tool = CodeReviewTool()

# Review a file
report = tool.review_file("/path/to/file.py")
print(report.to_summary())

# Review changed files (staged in git)
reports = tool.review_changed_files()
tool.print_summary(reports)

# Review a directory
reports = tool.review_directory("config/")
```

**Checks:**
- Security: hardcoded credentials, eval/exec, subprocess shell=True
- Performance: O(n²) patterns, regex compilation, import ordering
- Style: print() vs logging, TODO/FIXME comments, empty lines
- Complexity: cyclomatic complexity scoring
- Functions: line count, function count per file

**CLI:** `python -m config.code_review review <file>`
**CLI:** `python -m config.code_review changed`

## Integration

### Pre-commit Hook

Add to `.git/hooks/pre-commit` or use pre-commit framework:

```bash
#!/bin/bash
python -m config.validate || exit 1
python -m config.code_review changed
```

### Post-session Workflow

After completing a session, run:

```bash
# Record key events
python -m config.meta_reviewer start "Build health dashboard"
python -m config.meta_reviewer event <session_id> success "Dashboard created"
python -m config.meta_reviewer event <session_id> error "Type error on MaxOutputTokenEntry"
python -m config.meta_reviewer reflect

# Review code changes
python -m config.code_review review config/health_dashboard.py

# Check config
python -m config.validate
```

### CI Integration

Add to `.github/workflows/ci.yml`:

```yaml
- name: Validate config
  run: python -m config.validate

- name: Code review
  run: python -m config.code_review changed
```

## Research Foundation

This architecture is based on:

1. **SICA (Self-Improving Coding Agent)** — Meta Agent Loop with 17-53% gains from plan→execute→test→reflect cycle
2. **Red Queen Godel Machine** — Evolutionary self-improvement with non-stationary evaluation
3. **Self-Improving Loops** — Failure extraction and pattern learning
4. **LLM Code Review Automation** — Post-commit review with automated improvement suggestions

## Storage

All persistent data is stored in `~/.openhands-ext-v1/docs/`:
- `lessons_learned.json` — Lessons from successes/failures
- `meta_reviews/sessions.json` — Session history
- `meta_reviews/reflections.json` — Reflection data
- `meta_reviews/improvements.json` — Improvement history
- `failure_patterns.json` — Failure records

## Future Improvements

- [ ] Auto-apply low-risk suggestions (e.g., add print() → logging)
- [ ] Integrate with Hindsight for cross-session learning
- [ ] Add automated regression tests for each confirmed improvement
- [ ] Track improvement efficacy over time (did the change actually help?)
- [ ] Build a dashboard web UI for health/lessons/improvements
- [ ] Add PRINST framework alignment checks
- [ ] Implement VSM governance validation
