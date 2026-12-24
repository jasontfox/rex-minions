# Task labels

Replace random agent nicknames with the purpose assigned at delegation.
This independent change depends only on v0.4.0. It supersedes the nickname
rules for new watcher output. Keep the same session identity and recorded
activity semantics. Do not add segmentation, runtime collection or new
dependencies.

Use the optional threads.agent_path column only for a Codex delegation
identifier matching /root/ followed by one or more slash-separated ASCII
identifier segments (letters, digits, hyphen or underscore, 1–128 each).
Select the final segment only. Never forward the full hierarchy. Use a
validated agent_role when that identifier is unavailable, then Main for
confirmed roots and Agent otherwise. Apply the same policy to the confirmed root for session
metadata. Ignore nicknames, filesystem paths, titles, prompts and commands.
Keep the v1 name field at most 16 ASCII identifier characters, clipping
long task slugs at the end. Disambiguate with existing IDs, never by name.
A generic task slug cannot establish a more specific purpose.

Display underscores and hyphens as spaces and capitalize the initial
letter. Match both readable and original fragments in picker search.
Use TASK as the wide heading. Give the label up to 16 cells when space
permits and a shorter prefix in compact views, including 24×6. Preserve
thread ID, age, last record, counts, scrolling and existing resize hint.
Keep old feeds readable, including any legacy nicknames they already carry.

Verify nested paths, absent columns, invalid segments, duplicate tasks,
long labels, role and generic fallbacks, no nickname leakage, compact and
wide native frames, search and v0.3 interoperability against synthetic
fixtures. Run all existing suites on disposable Rex. No live installation.

## Coverage

A read-only check of Codex 0.180.0 state_5 found 844 populated delegation
paths among 944 threads, including nested delegations. The final segment
matched known task names assigned in this session. No roles were populated
in that sample. Older schemas without agent_path get role or generic
labels only. A role describes responsibility and need not identify a task.
Treat agent, worker, default, subagent and unknown case-insensitively,
and separator-only slugs, as missing task names. Test that worker with
role Reviewer becomes Reviewer, and worker without a role becomes Agent
on a child. Do not infer intent from a recent action.
