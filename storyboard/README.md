# Storyboard contract v2

The website can call this package locally. Python 3.10+ and the dependency in storyboard/requirements.txt are sufficient. From the repository root run

~~~sh
python -m storyboard "A courier races the sunrise" --seconds 15 --style "Ink anime"
python -m unittest discover -s storyboard
~~~

The CLI always uses a fixed offline action fixture. JSON goes to stdout and the fixture notice goes to stderr. Keep saved boards under ignored runs/ folders.

## Web integration

~~~python
from storyboard import generate, validate
from storyboard.prompts import keyframe_prompt, video_prompt
from storyboard.safety import check_text

board = generate("A courier races the sunrise", 15, "Ink anime")
validate(board)
shot = board["shots"][0]
still = keyframe_prompt(board, shot)
motion = video_prompt(board, shot)
~~~

- Existing function signatures are unchanged. Default generate now returns version 2. Use validate(board) for saved v1 and v2 boards. V1 remains structurally readable. The prompt builders require v2. Attach cast and shot fields before upgrading a legacy board. Never invent identities during validation.
- Characters have name, look, outfit and weapon_or_power. Each shot lists the exact names on screen in subject, a setting and a one-sentence action. A speaker may be an offscreen cast member. For silence both speaker and voice_line are null. Use [] for no effects.
- Keep shot IDs stable across edits. Pass the edited shot from the updated board to each builder. Both include only visible characters' descriptions. The first requests a starting still and the second describes the pose change. Contact frames are local and zero-based at 24 fps. Use null for no contact. A three-second shot permits frames 0 through 71.
- The app assigns 3–5 second shots adding to 10–30 whole seconds. The 15-second schedule is 4, 4, 4, 3. The shared [schema](schema.json) checks structure. validate also checks timing, identifiers, dialogue, cast references, action punctuation and v2 text. The sentence check is a heuristic and may reject abbreviations.
- Call check_text(text) server-side on raw ideas, edits and generated text. It returns None on a pass and raises ValueError on a known match or empty input. Show the rewrite guidance to the user. V2 validation scans string values and the builders recheck assembled prompts. The offline list covers selected names and normalized variants. It can miss unfamiliar people, aliases and languages or flag harmless names. It cannot establish originality or clear rights. Treat it as a preliminary check before any future live workflow.

## Generator boundary

The generate keyword generator takes a callable receiving idea, style and an ordered tuple of shot lengths. Legacy callbacks returning lists of v1 fields still produce v1 boards. The list-returning fake_generator fixture uses the fixed Tavi cast. New v2 adapters return exactly characters and shots, with creative fields only. The application owns id, seconds, version and fps.

The optional storyboard.claude_generator.claude_generator callable uses the [Anthropic Messages API](https://platform.claude.com/docs/en/api/messages). It requires explicit injection, LIVE=1 and server environment variables ANTHROPIC_API_KEY and ANTHROPIC_MODEL. Missing configuration raises RuntimeError before connecting. A malformed or unsafe creative response raises ValueError. No automatic retries or fallback to fake content. Never let client input select live mode, credentials or the model. Obtain owner approval before enabling paid calls.

Only mocked responses have been tested. Model availability, price and live output quality are unverified.
