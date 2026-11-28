# Aristotle Advisor: design

## Direction

Light Liquid Glass in NYU colours. White and soft-grey frosted glass floats over a pale lavender-grey
environment; NYU's violets carry the brand. Materials, shapes and motion follow Apple's Human Interface
Guidelines and the apple-design skill, but the colour, headings and accents are NYU's, so it reads as an
NYU tool rather than an Apple app. Earlier dark versions were dropped at the client's request.

## Layers

- **Environment** (`.environment`): a quiet off-white ground with soft violet daylight falling through
  tall windows (three blurred diagonal shafts in Light Violet 1 and Medium Violet 2), and faint grain.
  It replaces the coloured "orbs" that read as generated, and gives the glass something to bend.
  Decoration only (`aria-hidden`).
- **Liquid Glass, the control and navigation layer**: the contents sidebar,
  the step lists, the menu, the hover card, the source sheet. Mostly clear and lightly frosted (16px blur,
  saturation 1.9, brightness 1.05) so the light behind glows through; a 1.5px lensing rim drawn as a
  masked gradient ring, brightest on the side facing the pointer (`--ang`, set in `setupSpecular`);
  a soft inner edge glow; a soft violet shadow.
- **Regular material**: the memorandum and the composer sit on near-opaque frosted white so long text and
  typing stay crisp. The advisory lean is a Light Violet 2 platter.
- **Glyphs** are solid circles with white line icons in NYU's violets: NYU Violet for the advisory lean,
  Medium Violet 1 and 2 for the analyses, Light Violet 1 for the record, red only for the dissenting case.
- A glass element that contains other glass carries its material on a pseudo-element (`.bar-inner::after`)
  so it does not become a backdrop root and the menu inside it still blurs the page.

## NYU logo

The toolbar shows the NYU logo (`static/nyu-logo.png`: the torch box and the NEW YORK UNIVERSITY
wordmark, made transparent around the box with the artwork itself unchanged) beside the app name, and the
square torch mark (`static/nyu-mark.png`) on phones and as the browser-tab icon. The server reports the
files in `/api/config`; without them the violet "A" stays. An SVG from NYU's brand site can replace either
file (`nyu-logo.svg`, `nyu-mark.svg`) and is used first. Follow NYU's logo rules for clear space and do not
recolour or round the box.

## Top bar

Flat and full width, like apple.com: a 48px frosted band (page colour at 74%, blur 20px, saturation 1.8)
with a hairline under it, content held to the page's width. NYU logo and "Aristotle" on the left; small
text links on the right (Examples, Open saved memo), violet on hover; "New decision" is the one filled
button, shown once you leave the start screen. The material sits on `.bar-inner::after` so the Examples
menu can still blur the page behind it.

## Run controls

How a run is set up reads as one sentence, like a Shortcuts action: "Run a **free demo** with **all 40
sources**." Each bold phrase is a button that opens a small menu holding the real radio buttons (Demo /
Live; All traditions / Secular only / Choose traditions). Arrow keys move the choice, Enter or a click
closes, Escape returns to the phrase. Choosing traditions shows the tradition chips under the sentence.
The note beside the button says what the choice means (free and instant, or about $0.30 and 3 minutes).

The run button is plain violet: no gloss, no arrow, no keyboard badges (⌘↵ or Ctrl+Enter is in its
tooltip). Pressed, it reads "Starting" until the progress screen takes over.

## Shape

Capsules for every control (buttons, chips, facts, citation marks, toasts).
Windows 34px, lists and sidebars 26 to 30px, inner elements 14 to 22px, so corners stay concentric.
Hit areas are at least 44px through an `::after` extension.

## Type

NYU's typefaces are Gotham (primary; Book for text, Bold for heads) and Sentinel (serif, for a formal or
scholarly tone). Both are licensed through NYU, so they are not bundled. The font stack uses Gotham when it
is installed on the computer, otherwise Montserrat (a free geometric sans close to Gotham, self-hosted,
SIL Open Font License, `static/fonts/OFL-Montserrat.txt`), then Arial, which is NYU's own stated substitute.
Sizes: display 36 to 56px bold, titles 26 to 32px, section heads 22px bold, body 16px at 1.72 line height,
labels 13 to 15px. Group headers are uppercase 13px.

## Colour (better-colors)

**Two tiers.** Primitives are named by hue and step (`--violet-9`, `--neutral-11`) and never appear in a
rule. Semantic tokens are named by role (`--color-text-secondary`, `--color-accent-solid`) and are the only
colours the rules use. The increased-contrast variant repoints semantic tokens only. There are no colour
literals left in the rules apart from `#000` in masks and the print styles.

**Ramps (OKLCH, built by computation, not by eye).** The accent ramp holds NYU Violet's hue (304.5) with
chroma as a fixed proportion of each step's sRGB maximum and finer steps at the light end. NYU's own tints
are pinned where their role lands; all of them sit within 15 degrees of hue, so they read as one colour.
Only steps a role uses are declared.

| Step | Value | Pinned | Role |
|---|---|---|---|
| violet-3 | #eee6f3 | NYU Light Violet 2 | accent subtle (selected step, sidebar highlight, focus halo) |
| violet-4 | #e3dced | | text selection |
| violet-5 | #dad0e8 | | accent subtle hover, citation chip |
| violet-6 | #cdbfe1 | | accent border |
| violet-8 | #ab82c5 | NYU Light Violet 1 | strong accent border, muted glyph, environment light |
| violet-9 | #57068c | NYU Violet | the one solid fill, links, accent text |
| violet-10 | #450470 | | solid fill hover (pressing darkens) |
| violet-11 | #702b9d | NYU Medium Violet 1 | glyph fill, focus ring |
| violet-12 | #330662 | NYU Deep Violet | headings, shadow tint |
| violet-alt | #7b5aa6 | NYU Medium Violet 2 | category colour for the advice glyphs only |

Neutrals are tinted toward the same hue (chroma about 0.02): page #f5f4f7, text #1c1722 / #47424e / #645f6b,
placeholder #7f7987, strong border #a19ca9. Status ramps (danger 22°, warning 70°, success 150°; 78 to 154
degrees from the accent) carry four roles each: subtle background, border, solid, text. Ultra Violet was
removed: it was a second, unpinned accent within the same hue.

**One colour, one meaning.** Violet means interactive or selected. Labels, eyebrows, list markers and
"You decide." moved to neutral text; the secondary and footer buttons are neutral, so the one filled button
in each view (Run the advisor, Read the memorandum, Present) is the only coloured action. Kept as a brand
choice: large headings in Deep Violet, and the advisory-lean platter on Light Violet 2.

**Measured contrast** (WCAG 2 and APCA Lc). Token pairs on white: primary text 17.6:1 (Lc 104), secondary
9.7:1 (Lc 93), tertiary 6.2:1 (Lc 81), links 11.6:1 (Lc 95), headings 15.6:1, white on the solid fill
11.6:1, status text on its subtle background 6.8 to 7.4:1 (Lc 79 to 81). Rendered on the glass (sampled from
screenshots): the lowest text pair is 5.07:1 (Lc 67.5), tertiary sidebar headers over the violet light.

**Open findings (not changed; colour decisions):**
- MEDIUM: the textarea and decision-form input edges measure 1.33:1 against white; an input boundary needs
  3:1 (the label and white fill identify them today). Pointing `--color-border-default` at `--neutral-8`
  would give 2.7:1; `--neutral-9` 4.2:1.
- LOW: separators measure Lc 11 against white; dividers need about Lc 15 to stay discernible.

## Live run, the challenge, replay and presenting

- **Live previews.** While a run continues, each finished step opens into a one-line summary of what it
  found; clicking it (or Enter) opens the full text in the side sheet. The server keeps each step's
  output as it finishes (`Run._watch`), passing every call through unchanged; a test checks the
  memorandum is identical with and without it.
- **The challenge.** A card on the progress screen shows the advisor arguing with itself: what the
  synthesis favoured, the strongest case against it (with the number of claims it tests), and the
  advice after. When the dissent changed the lean, the old position is struck through and a
  "Revised the lean" badge pops in. The run then waits on "Read the memorandum" instead of jumping away.
- **Replay the run.** Any memorandum can replay its run on the progress screen, sped up, using its own
  saved texts, for showing the live experience without a three-minute wait or an API call.
- **Present.** A ten-slide walk through one memorandum (title with the NYU logo, the decision, how it
  works, what the analyses found, the dissent, the challenge, the lean, questions, sources by tradition,
  "You decide"). Arrow keys, space or a click move on; Esc leaves; F is full screen. Content reveals in
  sequence; the challenge slide plays before, against, after, then the strike and the badge.
  On short screens (820px tall or less, such as a 1280x720 projector) the slides tighten so every slide
  fits without scrolling; checked at 1024x768, 1280x720, 1280x800, 1366x768, 1440x900 and 1920x1080.

## How it works demo (stageshow)

The start screen's "How it works" and slide 3 of Present play a short loop of the product itself,
built with the stageshow kit: the decision sits on a satellite card, "Run the advisor" is clicked,
four analyses tick and fold into "Eight analyses", the dissent runs, the challenge panel opens with the
synthesis's position, the advice changes (old position struck, "Revised the lean"), it holds, then
"New decision" unwinds the run. About 13 seconds.

- Source lives outside the app (`scratchpad/ad/src`); the app ships only the built bundle,
  `static/demo/aristotle-demo.js` and `.css`, mounted by `mountDemo()` in `app.js`
  (`window.AristotleDemo.mount(el, {play})`, which returns an unmount). If the bundle fails to load,
  the start screen hides the section and slide 3 keeps its plain text flow.
- Colours come from the app's semantic tokens (`--color-*`), mapped onto the kit's `--ss-*` tokens,
  so the demo follows the palette and the increased-contrast variant.
- On phones (below 600px) the decision moves inside the window and gives way to the run.
- Reduced motion shows a still poster of the payoff (the changed advice), not the loop.
- It is decorative (`aria-hidden`); a visually hidden sentence describes the same sequence.
- Film gate (`film.mjs --gate`) passes at 1440 and 390 wide. The one line it raises in place, "kit
  override: .ss-check__fill", is a false positive: the kit's own Check CSS is bundled into
  `aristotle-demo.css`, whose path lacks `/kit/`. Served from a `/kit/` path, the gate reads
  "rehearsal passed" at both widths.

## Motion (apple-design)

Springs (damping ratio and response) for everything a person can touch: the source sheet (drag, flick,
rubber-band, interrupt), the contents highlight, the menu,
the hover card and the toast. Glass forms with blur, tint and scale together. Finished steps fill in as
violet check circles. Every control has a press state.

## Accessibility variants

- Reduced motion: fades replace movement; spinners stop.
- Reduced transparency: the environment shapes are removed and every material becomes solid
  (#fbfafc, reading window #fff).
- Increased contrast: secondary labels go near black, separators and rims darken.
- Print: plain black on white, chrome removed.
- Keyboard: every control is reachable by Tab, including "Open saved memo" (a real button that opens
  the file picker).
