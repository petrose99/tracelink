# How the live model held up in the app: `python -m agent.measure_live`

Judges bring their own model key, and the video shows "Brief me" running live, so the agent has to work when the
model is slow, busy or says nothing. This page records one run of every agent button against a running
`python server.py` with the live key, and what changed in the app because of earlier runs.

## The run (4 December 2026)

`python -m agent.measure_live http://127.0.0.1:8811` drives the server over HTTP the way the case page does, on the
demo world, one firm per check (NV-T-037, 041, 043, 047, 051, 055, 061, 063, 067). Per request it records the HTTP
status, seconds in all, seconds until the first model answer, model calls, tokens in and out, which model answered,
and whether the answer was empty or replaced by the version written from the checks. No key, prompt or model text is
stored. Every row is in [results/live-model.json](../results/live-model.json).

The configured model was `gemma-4-31b-it` on Google AI Studio, with `gemini-3.5-flash-lite` as the backup. Gemma
answered HTTP 503 on the first call. From then on each run started on the backup (see "What changed" below), and
every answer came from `gemini-3.5-flash-lite`.

| Button | Runs | Model calls | Median seconds | Slowest | Tokens in / out | Errors on screen | What the officer got |
|---|---|---|---|---|---|---|---|
| Brief me | 9 | 10 | 5.0 | 22.7 | 22,752 / 5,566 | 0 | 9 briefs from the model, 44 lines, none removed |
| Brief me, case unchanged | 9 | 0 | 0.0 | 0.0 | 0 / 0 | 0 | the same 9 briefs, dated, no model call |
| Ask (the example question) | 9 | 12 | 3.8 | 15.9 | 8,373 / 2,830 | 0 | 3 answers, 6 "the records do not answer this" |
| Test the explanations | 9 | 9 | 2.1 | 7.8 | 2,922 / 1,135 | 0 | 6 picked by the model, 3 from the scripted list, labelled |
| Links the agent suggests | 3 | 11 | 12.0 | 14.7 | 38,474 / 603 | 0 | the scripted suggestions, labelled "The model gave no suggestions" |

Three requests sent at once, as from three tabs (Brief me on NV-T-037, Ask on NV-T-041, Brief me on NV-T-043), all
came back. The second waited 2.0 s and the third 1.7 s. While they waited, `/api/agent/queue` showed them 1 and 2
places back, and the page shows the same thing: "Waiting for the agent (1 ahead: Brief me on NV-T-041)".

The measured pass used 45 model calls. Another 22 went on finding out why the suggestions came back empty (below),
so the session used 67 calls in all, over the 60 planned.

## What changed

The numbers from earlier sessions are the "before":

- **A second request while the agent was busy got a 429 error on screen.** This happened in the 4zi and 4zs
  sessions: two tabs, or Brief me and the suggestions at once, and the later one failed. Now agent runs take turns
  in the order asked (`tracelink/agentqueue.py`). The page shows its place in the line, and a run that waits more
  than 4 minutes is turned away with a Retry button and the message that nothing was run.
- **Every run asked Gemma first.** In the 3 December measurement Gemma refused every first call, so a brief cost
  2.2 calls and took 30 s at the median. Now a model that answers 503 or 429 is skipped for the next 10 minutes
  (`LLM_REST_SECONDS`), and the brief says the backup answered. Brief me now costs 1.1 calls and 5.0 s at the median.
  Part of that drop is the model service being faster on the day: the same backup answered both runs.
- **Brief me asked the model again for a case nobody had changed.** The server now keeps the last brief beside the
  case copy with a fingerprint of the copy's records (`agent/fingerprint.cypher`: every node and link except the
  agent's own runs, texts, guesses and settings). While the fingerprint is unchanged, Brief me shows that brief again
  with the date it was written and no model call; "Brief me again" asks the model anyway. Pulling a record into the
  copy, "Get changes" or an officer's rejection changes the fingerprint, so the next Brief me is new.
- **A run had no overall time limit.** Each model call could wait 60 s, and a run that fell back could make four.
  Now a run's model calls stop after 120 s (`LLM_RUN_SECONDS`). After that the brief is the one written from the
  checks, with a note saying why. The page gives up after 7 minutes, including the wait in line, and offers Retry.
- **An empty answer could leave a card blank.** Brief me already fell back to the brief written from the checks. Now
  the suggestions do too: when the model reads the case but proposes nothing, the page shows the scripted suggestions
  for the demo case with "The model gave no suggestions, so these are the scripted suggestions for this demo." The
  explanations card no longer says "no model key" when a key is set but the model's pick could not be used.
- **Nothing recorded what a run cost.** Every Brief me and Ask run now keeps its model calls, tokens in and out and
  seconds waiting for the model on its `(:AgentRun)` node in the case copy. "How the agent worked" shows them, for
  example "1 model call · 2,480 tokens in, 610 out · 4.1 s waiting for the model". The suggestions and explanations
  cards show the same line.

## What did not work

- **The model proposes no links.** On all three cases it read the firm's register entry, money and checks (3 to 5
  calls), then answered with a summary and no guess. A prompt that told it to start from what the checks found made
  it read more (9 to 10 calls a case) and still produced nothing usable. On NV-T-047 it proposed a director link the
  register already holds, which Tracelink refused. That prompt was not kept. The demo cases show their scripted
  suggestions, labelled. A likely fix is to give suggestions fixed steps like Brief me: Cypher lists the candidate
  links, and the model only picks and words them.
- **The example question fits three of the nine cases.** "Do these firms pay each other?" was answered on NV-T-047,
  051 and 055, where the firms in the case do pay each other. On the six others Ask said the records do not answer
  it. On NV-T-063 the reason was a 503 from the backup, not the records.
- **Two explanation runs got no answer.** On NV-T-043 and NV-T-055 the backup answered 503, Gemma was resting, and
  the scripted list was used, labelled "The model did not answer". On NV-T-067 the model's pick had no lawful
  explanation, so the scripted list was used.

One run on one day is a small sample. The times depend mostly on the model service.

## Run it yourself

```
LLM_API_KEY=… python server.py --port 8811 --cases /tmp/live-cases --office off
python -m agent.measure_live http://127.0.0.1:8811 --budget 60 --pause 4 --guesses 3
```

`--budget` stops before the model calls pass it, and `--pause` spaces the calls. A 429 or 503 from the model service
is recorded as a finding and not retried in a loop. The tests (`tests/test_live_model.py`) cover the same behaviour
with the model stubbed: an empty answer, a run out of time, overlapping requests, a full line, a reused brief and the
cost recorded in the trace.
