# Old bugs the Blood port met

What today's code gets wrong on some input, and what the port does about it. A port matches the old answer unless a line
here says it differs on purpose.

| Where | Input | Today | The port |
|---|---|---|---|
| `state.parse` | `Program change 0, controller 1, value 2` (and `Control change 0, program 5`) | raises `TypeError` | differs on purpose: no event (`applogic.state.parse`) |
| `retune.write_star` | a tone.csv with CRLF line ends | every line comes back with LF, though its doc says no other byte changes | the same (`applogic.retune.star_text`) |
| `onboarding.scored_pass` | two passes logged, none scored | says "2 passs logged" | the same (`applogic.onboarding`) |
| `RigState.feed` | CC 24, 26 or 31 with value 127 on MIDI channel 1: DELAY, LEAD or MOD on a preset without `fx` (only Maiden Harmony today, which SW1-5 don't load) | turns the tuner on, and the rig mutes | the same (`applogic.rig`) |

`aseqdump` never prints the first one, so no real input meets the difference.
