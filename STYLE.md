# AML Smart Guard Instagram post style

Every feed post is 1080x1350 and rendered with `tools/post_engine.py` so it matches the existing grid.

## Rotation (alternate colour and imagery)
The grid repeats a four-post cycle:

1. **purple** – deep violet gradient, glowing bottom-right, faint network globe, white type
2. **photo** – full-bleed photograph (subject alternates: **people** at work / **landscape** metaphor)
3. **light** – warm off-white (#F6EFEB), faint lilac network globe, deep purple type
4. **photo** – the other photo subject

So: purple → photo → light → photo → purple … and photo subjects alternate people → landscape → people.
`state/rotation.json` records the last style, last photo subject and recently used photos. Read it to pick the next post and update it after publishing.

## Layout (same on every style)
- Logo top-left (white on purple/dark photos, purple on light/light photos)
- Small uppercase kicker with wide tracking, e.g. `REAL ESTATE • CHOOSING AML SUPPORT`, `INDUSTRY UPDATE` + date, `AUSTRAC REPORTING INSIGHT` (optional on photo posts)
- Headline: Instrument Sans, 2–3 short lines, sentence case, ends with a full stop or question mark
- Accent bar: short #8638EC bar with a faint extension
- Sub-line: one or two short sentences
- Thin divider + small footer naming the audience: "Practical AML for real estate." / "…for accounting firms." / "…for legal firms."
- `amlsmartguard.com.au` on purple and light posts (optional on photos)
- "Powered by LexisNexis" pill bottom-left

## Photos
- Editorial, natural light, calm and premium. People: Australian professionals at work (agents, accountants, lawyers, clients at a table), never shown as suspects or criminals. Landscapes: mist, mountains, desert, coast, sky – used as a metaphor for the headline.
- The subject sits on the right; the left 55% must be calm (wall, sky, mist, sand) so text reads. `tone` is `dark` for dark photos (white text) and `light` for light photos (purple text).
- The renderer prints a text-area check. If it says TOO BUSY, change `focus_x`, `tone` or the photo.
- No readable screens, documents, logos, brand names, flags, currency notes or public figures.
- Source: free Pexels photos (pexels.com). Download with `https://images.pexels.com/photos/<id>/pexels-photo-<id>.jpeg?auto=compress&cs=tinysrgb&h=1800`.

## Spec example
```json
{"style":"photo","photo":"photo.jpg","tone":"light","focus_x":0.2,
 "headline":"Who really\ncalls the shots?","sub":"Beneficial ownership includes control.",
 "footer":"AML for accounting firms","website":false}
```
