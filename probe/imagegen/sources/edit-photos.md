# Edit-task source photos: manifest

Collected 2026-12-01 from Wikimedia Commons, CC0 files only. Every kept image was looked at (Read) and read by `bin/see` (Qwen3-VL-8B, local). Kept files live in `/Users/alcatraz627/Code/local-models/.claude/output/20261201-edit-sources/candidates/`. Nothing in the repo outside this output folder was touched.

How the licence was checked: for each kept file I fetched its own Commons file page and the API metadata, and read the licence line there. Three of the files are Unsplash photos mirrored on Commons; the Commons page says they were published on Unsplash before 5 June 2017 under CC0, and it links the Unsplash photo. I did not open the Unsplash page itself (Commons carries the CC0 statement).

Processing: originals downloaded to `candidates/originals/`, then saved as JPEG quality 90, long side at most 1024, with `/Users/alcatraz627/Code/local-models/.venv/bin/python` and PIL. Two files were also cropped (noted below). The "768 px short side" rule was applied to the source image, not to the 1024-long-side output (a landscape output is under 768 on its short side by construction).

## Slot 1: head-and-shoulders portrait, neutral expression, plain background

Weakest slot. Read the double-check note.

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-edit-sources/candidates/portrait.jpg`, 889x1024
- Page: https://commons.wikimedia.org/wiki/File:Gray-haired_man_portrait_(Unsplash).jpg
- Origin: https://unsplash.com/photos/6anudmpILw4
- Author: Foto Sushi (fotosushi)
- Licence, quoted from the page: "This image is from Unsplash and was published prior to 5 June 2017 under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata field: CC0.
- Source size: 5760x3840. Cropped to the region x 1500-4400, y 500-3840 (head and shoulders), then resized.
- I saw: an adult man, short grey hair, black rectangular glasses, olive polo shirt, plain grey gradient studio backdrop, shoulders and upper chest in frame, no text, one person.
- `see` said: middle-aged to older man, graying hair, glasses, light goatee, dark green polo, solid neutral gray studio background; expression "neutral to slightly amused, with a subtle smile"; gaze up and to the side.
- Double-check: the expression is a closed-mouth half-smile and the gaze is off-camera, so it is not a true neutral and not a straight-to-camera shot. A smile edit is still a visible change (closed to open smile), but a stricter neutral photo would be better. The face is large in the crop, which is good for expression edits.

## Slot 2: person standing, waist up, plainly coloured top

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-edit-sources/candidates/person.jpg`, 1024x1024
- Page: https://commons.wikimedia.org/wiki/File:Always_smile_(Unsplash).jpg
- Origin: https://unsplash.com/photos/gKbrJTDV6os
- Author: michael m_minimal (Toronto)
- Licence, quoted from the page: "This image is from Unsplash and was published prior to 5 June 2017 under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata field: CC0.
- Source size: 3746x3746. Resized only, no crop.
- I saw: one young man, short dark hair, light stubble, laughing with teeth showing, looking at the camera, plain cream crewneck sweatshirt, arms down, framed from the head to about the hips, flat pale green-yellow backdrop. No text.
- `see` said: plain white long-sleeved crewneck, solid pale greenish-yellow backdrop, subject fully in frame, no text or logo; the only "unsuitable" points it raised were taste ones (open smile, looking at camera).
- Double-check: he is already smiling broadly, so this image is wrong for slot 1 but right for slot 2 (top colour or material). The cream top against a pale green backdrop is low contrast, so a colour change should be easy to judge. "Standing" is implied (arms hanging, frontal), the legs are not shown.

## Slot 3: pet alone, clearly visible, simple background (dog)

Primary:
- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-edit-sources/candidates/pet-dog.jpg`, 889x1024
- Page: https://commons.wikimedia.org/wiki/File:Top_Dog_(Unsplash).jpg
- Origin: https://unsplash.com/photos/eIJuI0TW0sQ
- Author: Gabriel Jimenez (gabrielj_photography)
- Licence, quoted from the page: "This image is from Unsplash and was published prior to 5 June 2017 under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata field: CC0.
- Source size: 5184x3456. Cropped to x 1900-4900, y 0-3456 around the dog, then resized.
- I saw: one tan and white speckled dog sitting upright facing the camera, erect ears, amber eyes, soft blurred pale background, dog cut off at the bottom of the frame (front legs and chest in view, hind end partly).
- `see` said: muscular medium-to-large dog, short dappled brown and cream coat, sitting upright, direct gaze; background softly blurred natural scenery in white, gray and light green. No text or second animal.
- Double-check: the bottom of the dog is cropped (no full paws). Good for "place into another scene" only if the scene tool tolerates a cut-off body; the alternate below is a full body.

Alternate (full body, busier background):
- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-edit-sources/candidates/pet-dog-alt.jpg`, 1024x683
- Page: https://commons.wikimedia.org/wiki/File:Stray_dog_in_Arecibo,_PR.jpg
- Author: Jsw618 (own work)
- Licence, quoted from the page: "I, the copyright holder of this work, hereby publish it under the following license: This file is made available under the Creative Commons CC0 1.0 Universal Public Domain Dedication."
- Source size: 6000x4000. Resized only.
- I saw: one brindle and white dog lying on grass and gravel, whole body in frame, mouth open, looking at the camera.
- `see` said: medium brindle dog with white markings, lying on grass, dry leaves and bare soil; flagged the cluttered ground as the main downside.
- Double-check: the ground is leafy and uneven, so the background is not simple. It is here only because the full body is visible.

## Slot 4: second scene without an animal (empty bench)

No clean sofa or doorstep image turned up; a park bench is allowed by the brief.

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-edit-sources/candidates/scene-bench.jpg`, 1024x771
- Page: https://commons.wikimedia.org/wiki/File:Banco_de_jard%C3%ADn_(parque_Abelardo_S%C3%A1nchez).jpg
- Author: Hetemacaba (own work), park in Albacete, Spain
- Licence, quoted from the page: "I, the copyright holder of this work, hereby publish it under the following license: This file is made available under the Creative Commons CC0 1.0 Universal Public Domain Dedication."
- Source size: 4080x3072. Resized only.
- I saw: an empty two-section wooden park bench with metal ends, centred, facing the camera, green hedge behind, trees above, dappled sunlight, bare dirt in front. No person, no animal, no text.
- `see` said: weathered wooden park bench on a dirt path, dense hedge and trees behind, dappled light; no animal or person mentioned.
- Double-check: the seat is fully visible and wide enough for a medium dog or a cat. Shadows from the trees fall across the seat and ground, which a pasted pet must match.

## Slot 5 (optional): a different animal (cat)

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-edit-sources/candidates/pet-cat.jpg`, 1024x797
- Page: https://commons.wikimedia.org/wiki/File:Manx_cat_Latte.jpg
- Author: Hekl01999 (own work)
- Licence, quoted from the page: "I, the copyright holder of this work, hereby publish it under the following license: This file is made available under the Creative Commons CC0 1.0 Universal Public Domain Dedication."
- Source size: 2048x1594. Resized only.
- I saw: one ginger and white cat (a Manx, so no visible tail) standing on a grey fleece blanket, whole body in frame, looking at the camera, plain light wall behind.
- `see` said: ginger tabby with white paws and chest on a grey textured blanket, plain light wall; a keyboard edge is visible behind the cat.
- Double-check: a black and white piano keyboard shows low behind the cat, partly hidden by its body. The cat is a different species and colour from the dog, so a "combine both pets" task is easy to score.

## Rejected

Of about 60 candidates downloaded and looked at as contact sheets, the finalists above were each read at full size. Thumbnails and originals are in `candidates/browsed/` and `candidates/originals/`.

- Man with a white beard and glasses (Unsplash, Angelina Litvin, CC0), `candidates/rejected/portrait-b.jpg`: neutral and straight to camera, but black and white and the beard hides the mouth, so a smile edit would be mostly invention.
- Bench on pavement (Wooden bench with backrest and one armrest, Max.spicer, CC0), `candidates/rejected/scene-bench2.jpg`: a pedestrian's legs are visible at the top, litter and weeds under the seat.
- Man standing on street (Unsplash, chelsea ferenando, CC0): plain white tee, waist up, but cars and a building behind; second choice for slot 2, original kept in `candidates/originals/person2-orig.jpg`.
- Other portraits (Portrait of a man, Face portrait, Curly hair and freckles, Irenio Dionzio, Brunette woman, Soft Curls, and similar): busy, dark or blurred backgrounds, extreme close-ups, off-camera or dramatic poses, or a hand on the face.
- Cats and dogs with clutter: Stray dog Chihuahua selfie, The dog Bruno, Catahoula on a bed, Doggg, Mi gato verde (plants over face), Wolf's cat Mila (guitar amp), Petit Chatton 18 (kitten pile), Cat in the middle (rubble).
- Sofa searches (several Unsplash interiors): full rooms with other furniture, or a close-up with no usable seat. No doorstep found beyond front-door series that were not checked at full size.
- Wikimedia portraits of named people (athletes, academics, staff): skipped as identifiable individuals.
- The Oxford-IIIT Pet dataset and Pexels were not used: the dataset is only offered as a roughly 800 MB archive, and Pexels pages are not reachable by search from here, so no licence line could be read on an image page.

## Items for a person

- Open `portrait.jpg` and decide whether the half-smile and sideways gaze are acceptable for the "to a smile" task.
- Confirm you are comfortable with Unsplash-mirrored CC0 files (the Unsplash page itself was not opened).
- The attributions above can go in `probe/imagegen/sources/` notes; CC0 needs none, but recording author and page URL costs nothing.
