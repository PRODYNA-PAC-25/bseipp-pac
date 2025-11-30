"""Formatting utilities for LLM context and outputs."""

from typing import List

from logic.retrieval.search_query import SearchResult


def format_search_results_for_llm(results: List[SearchResult]) -> str:
    """
    Format search results as context for the LLM.

    Structure:
    - Summary of number of results
    - Each result with:
      - Title and source
      - Content (with context)
      - Metadata (tags, vendor)
      - Relevance score

    Args:
        results: List of SearchResult objects (or RankedSearchResult)

    Returns:
        str: Formatted context string
    """
    if not results:
        return "No results found."

    lines = [f"Found {len(results)} relevant documentation sections:", ""]

    for i, result in enumerate(results, 1):
        # Use composite_score if it's a RankedSearchResult, otherwise use score
        score = getattr(result, "composite_score", result.score)

        lines.extend(
            [
                f"--- Result {i} (score: {score:.2f}) ---",
                f"Title: {result.title}",
                f"Source: {result.source} ({result.vendor})",
                f"Tags: {', '.join(result.tags) if result.tags else 'None'}",
                "",
                "Content:",
                result.get_full_context(),
                "",
            ]
        )

    return "\n".join(lines)


def format_playbook_output(playbook: dict) -> str:
    """
    Format a playbook dict into human-readable markdown.

    Args:
        playbook: Playbook dict with steps, prerequisites, etc.

    Returns:
        str: Markdown-formatted playbook
    """
    lines = [
        f"# {playbook.get('title', 'Playbook')}",
        "",
        f"**Overview**: {playbook.get('overview', 'N/A')}",
        "",
    ]

    # Prerequisites
    if playbook.get("prerequisites"):
        lines.extend(["## Prerequisites", ""])
        for prereq in playbook["prerequisites"]:
            lines.append(f"- {prereq}")
        lines.append("")

    # Estimated time
    if playbook.get("estimated_time"):
        lines.extend([f"**Estimated Time**: {playbook['estimated_time']}", ""])

    # Steps
    if playbook.get("steps"):
        lines.extend(["## Steps", ""])
        for step in playbook["steps"]:
            lines.extend(
                [
                    f"### Step {step['step']}: {step['title']}",
                    "",
                    step.get("description", ""),
                    "",
                ]
            )

            # Commands
            if step.get("commands"):
                lines.extend(["**Commands:**", "```bash"])
                for cmd in step["commands"]:
                    lines.append(cmd)
                lines.extend(["```", ""])

            # Code snippets
            if step.get("code_snippets"):
                for snippet in step["code_snippets"]:
                    lang = snippet.get("language", "")
                    code = snippet.get("code", "")
                    lines.extend([f"```{lang}", code, "```", ""])

            # Verification
            if step.get("verification"):
                lines.extend(["**Verification:**", f"{step['verification']}", ""])

            # Troubleshooting
            if step.get("troubleshooting"):
                lines.extend(["**Troubleshooting:**", ""])
                for issue in step["troubleshooting"]:
                    lines.append(f"- {issue}")
                lines.append("")

    # Validation
    if playbook.get("validation"):
        validation = playbook["validation"]
        lines.extend(
            [
                "## Validation",
                "",
                validation.get("description", ""),
                "",
            ]
        )

        if validation.get("tests"):
            lines.extend(["**Tests:**", ""])
            for test in validation["tests"]:
                lines.append(f"- {test}")
            lines.append("")

    # Sources
    if playbook.get("sources"):
        lines.extend(["## Sources", ""])
        for source in playbook["sources"]:
            title = source.get("title", "Unknown")
            src = source.get("source", "Unknown")
            relevance = source.get("relevance", "unknown")
            lines.append(f"- [{title}] ({src}) - Relevance: {relevance}")
        lines.append("")

    return "\n".join(lines)


def format_execution_plan(plan: dict) -> str:
    """
    Format execution plan dict into human-readable markdown.

    Args:
        plan: Execution plan dict with phases, dependencies, etc.

    Returns:
        str: Markdown-formatted execution plan
    """
    lines = [
        f"# {plan.get('goal', 'Execution Plan')}",
        "",
        f"**Vendor**: {plan.get('vendor', 'N/A').upper()}",
        "",
        f"**Overview**: {plan.get('overview', 'N/A')}",
        "",
    ]

    # Architecture
    if plan.get("architecture"):
        lines.extend(["## Architecture", "", plan["architecture"], ""])

    # Prerequisites
    if plan.get("prerequisites"):
        lines.extend(["## Prerequisites", ""])
        for prereq in plan["prerequisites"]:
            lines.append(f"- {prereq}")
        lines.append("")

    # Estimated time
    if plan.get("estimated_total_time"):
        lines.extend([f"**Estimated Total Time**: {plan['estimated_total_time']}", ""])

    # Execution Plan
    if plan.get("execution_plan") and plan["execution_plan"].get("phases"):
        lines.extend(["## Execution Plan", ""])

        for phase in plan["execution_plan"]["phases"]:
            lines.extend(
                [
                    f"### Phase {phase['phase']}: {phase['name']}",
                    "",
                    f"**Description**: {phase.get('description', 'N/A')}",
                    f"**Estimated Time**: {phase.get('estimated_time', 'N/A')}",
                    "",
                ]
            )

            if phase.get("tasks"):
                for task in phase["tasks"]:
                    task_id = task.get("task_id", "")
                    title = task.get("title", "Unknown task")
                    lines.extend([f"#### {title} ({task_id})", ""])

                    if task.get("why_first"):
                        lines.extend([f"*{task['why_first']}*", ""])

                    if task.get("note"):
                        lines.extend([f"*Note: {task['note']}*", ""])

                    if task.get("parallel_execution_possible"):
                        parallel_with = task.get("parallel_with", [])
                        if parallel_with:
                            lines.extend(
                                [
                                    f"*Can run in parallel with: {', '.join(parallel_with)}*",
                                    "",
                                ]
                            )

                    # Steps for this task - SHOW FULL DETAILS
                    if task.get("steps"):
                        for step in task["steps"]:  # Show ALL steps with full details
                            # Handle both dict and string steps
                            if isinstance(step, dict):
                                step_num = step.get("step", "?")
                                step_title = step.get("title", "")
                                step_desc = step.get("description", "")

                                # Step header
                                lines.extend(
                                    [
                                        f"##### Step {step_num}: {step_title}",
                                        "",
                                        step_desc,
                                        "",
                                    ]
                                )

                                # Commands
                                if step.get("commands"):
                                    lines.extend(["**Commands:**", "", "```bash"])
                                    lines.extend(step["commands"])
                                    lines.extend(["```", ""])

                                # Code snippets
                                if step.get("code_snippets"):
                                    for snippet in step["code_snippets"]:
                                        lang = snippet.get("language", "bash")
                                        code = snippet.get("code", "")
                                        lines.extend(
                                            [
                                                f"**{lang.title()} Example:**",
                                                "",
                                                f"```{lang}",
                                                code,
                                                "```",
                                                "",
                                            ]
                                        )

                                # Verification
                                if step.get("verification"):
                                    lines.extend(
                                        [
                                            "**Verification:**",
                                            "",
                                            step["verification"],
                                            "",
                                        ]
                                    )

                                # Troubleshooting
                                if step.get("troubleshooting"):
                                    lines.extend(["**Troubleshooting:**", ""])
                                    for issue in step["troubleshooting"]:
                                        lines.append(f"- {issue}")
                                    lines.append("")
                            else:
                                # String step (simplified - fallback)
                                lines.append(f"- {step}")
                        lines.append("")

    # Dependencies graph
    if plan.get("dependencies_graph"):
        lines.extend(["## Dependencies", ""])
        for task_id, deps in plan["dependencies_graph"].items():
            if deps:
                lines.append(f"- **{task_id}** depends on: {', '.join(deps)}")
            else:
                lines.append(f"- **{task_id}** (no dependencies)")
        lines.append("")

    # Post-deployment
    if plan.get("post_deployment"):
        post = plan["post_deployment"]
        lines.extend(["## Post-Deployment", ""])

        if post.get("validation"):
            lines.extend(["**Validation:**", post["validation"], ""])

        if post.get("next_steps"):
            lines.extend(["**Next Steps:**", ""])
            for step in post["next_steps"]:
                lines.append(f"- {step}")
            lines.append("")

        if post.get("security_recommendations"):
            lines.extend(["**Security Recommendations:**", ""])
            for rec in post["security_recommendations"]:
                lines.append(f"- {rec}")
            lines.append("")

    # Sources
    if plan.get("all_sources"):
        lines.extend(["## Sources", ""])
        for source in plan["all_sources"][:10]:  # Show first 10 sources
            title = source.get("title", "Unknown")
            src = source.get("source", "Unknown")
            lines.append(f"- [{title}] ({src})")
        if len(plan["all_sources"]) > 10:
            lines.append(f"   ... and {len(plan['all_sources']) - 10} more sources")
        lines.append("")

    return "\n".join(lines)
