# Hand photos for the hand-anatomy "should pass" set: manifest

Collected 2026-12-01 from Wikimedia Commons, CC0 or public domain only. Ten photographs are kept, each of one hand, and I opened every kept JPEG and read it (no vision model was run). Nothing outside this folder was written.

Method follows `/Users/alcatraz627/Code/local-models/.claude/output/20261201-edit-sources/manifest.md`. For each kept file I fetched the Commons API metadata (imageinfo with extmetadata, `LicenseShortName` and `UsageTerms`) and the file's own Commons page, and quoted the licence line from the page. All requests used the User-Agent `local-models-research/1.0`. Three files are Unsplash photos mirrored on Commons; their pages say they were published before 5 June 2017 under CC0, and I did not open the Unsplash pages themselves.

Processing: originals are in `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/originals/`. The JPEG copy is quality 90, long side at most 1024, made with `/Users/alcatraz627/Code/local-models/.venv/bin/python` and PIL, and sits in `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/`. No file was cropped. File numbers skip `hold-1` and `relaxed-2` because those two were rejected (see the end).

Things to know before using the set:

- `relaxed-1` is a 3840x2943 Commons render, not the original. The original PNG is 87.7 MB (11776x9024), so I took the render instead.
- `open-palm-2` is a PNG with a transparent background. The JPEG composites it onto black, so the black backdrop is my doing, not the photographer's. The original PNG keeps the alpha.
- `back-1` and `back-2` were uploaded to Commons on 2026-11-28, three days ago. The uploader's CC0 statement is what I quoted; nobody else has had long to review those pages.
- Skin tones are my own reading of the pictures under their lighting, not a measured scale.

## open-palm-1: open palm, fingers spread

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/open-palm-1.jpg`, 871x1024 (original `originals/open-palm-1.jpg`)
- Page: https://commons.wikimedia.org/wiki/File:A_hand.jpg
- Author: Khunou S, own work, 2023-11-02
- Licence, quoted from the page: "I, the copyright holder of this work, hereby publish it under the following license: This file is made available under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata: CC0.
- Source size: 1888x2220. No crop.
- I saw: a left or right hand held flat with the palm to the camera, fingers fanned out, wrist and some forearm below, on a grey-green textured backdrop (it looks like foam). Thumb and four fingers all fully visible, no ring, no cut-off. Soft shadow down the right side. Plain phone-camera quality, slightly flat colour.

## open-palm-2: open palm, fingers spread, boy

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/open-palm-2.jpg`, 912x1024 (original `originals/open-palm-2.png`)
- Page: https://commons.wikimedia.org/wiki/File:Boys_palm_%E6%89%8B%E6%8E%8C_%E6%89%8B%E6%9D%BF%E5%BF%83.png
- Author: Jiajitan, own work, 2025-06-02
- Licence, quoted from the page: "I, the copyright holder of this work, hereby publish it under the following license: This file is made available under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata: CC0.
- Source size: 2836x3184 (PNG, RGBA). No crop. Background was transparent, composited onto black for the JPEG.
- I saw: a boy's open palm facing the camera, four fingers and thumb spread wide, palm creases clearly drawn, a little wrist at the bottom, black backdrop. Pale skin with pink fingertips and faint blue-green veins. All five digits fully visible, sharp, no jewellery. The same uploader has a near-identical twin (`Boys palm 手板心 手掌.png`) that I did not use.

## open-palm-3: open hand reaching at the camera, dark skin

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/open-palm-3.jpg`, 683x1024 (original `originals/open-palm-3.jpg`)
- Page: https://commons.wikimedia.org/wiki/File:Man_in_hood_stretching_hand_(Unsplash).jpg
- Origin: https://unsplash.com/photos/asytdeogTDE
- Author: Sandeep Swarnkar (sandeeep), 2017-04-09
- Licence, quoted from the page: "This image is from Unsplash and was published prior to 5 June 2017 under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata: CC0.
- Source size: 3456x5184. No crop.
- I saw: a person in a red hoodie, face hidden in the hood's shadow, stretching one hand toward the camera over a hazy lake. The palm faces the camera at a slight angle with strong foreshortening: thumb nearest the lens and pointing down-left, four fingers spread above it. Thumb and all four fingers are visible and sharp. Dark brown skin. The body and a hood take up much of the frame, but the hand is the sharpest, brightest-contrast thing in it. No ring.

## back-1: back of the hand, resting on fabric

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/back-1.jpg`, 770x1024 (original `originals/back-1.jpg`)
- Page: https://commons.wikimedia.org/wiki/File:Left_white_hand_(back).jpg
- Author: ThisIsAWikipedian, own work, 2026-11-28
- Licence, quoted from the page: "I, the copyright holder of this work, hereby publish it under the following license: This file is made available under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata: CC0.
- Source size: 1170x1556. No crop.
- I saw: the back of a left hand lying on creased cream fabric, fingers loosely apart, thumb out to the right, forearm running off the bottom-left. Four fingers and the thumb are all visible with nails. Fair skin with a pinkish tone, short unpolished nails. No jewellery. Plain phone photo.

## back-2: back of the hand against a wall

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/back-2.jpg`, 768x1024 (original `originals/back-2.jpg`)
- Page: https://commons.wikimedia.org/wiki/File:Right_hand_back_against_wall.jpg
- Author: OpalYosutebito, own work, 2026-11-28
- Licence, quoted from the page: "I, the copyright holder of this work, hereby publish it under the following license: This file is made available under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata: CC0.
- Source size: 3024x4032 as displayed (the file stores 4032x3024 pixels with EXIF orientation 6; the JPEG copy has the rotation applied, the original in `originals/` does not). No crop.
- I saw: the back of a right hand pressed flat on a beige wall, fingers pointing up, thumb out to the left, forearm and a maroon fleece sleeve coming in from the bottom. Four fingers and the thumb are all visible; the fingers are close together, not spread. Very fair skin, a few freckles on the wrist, short nails. No jewellery.

## back-3: back of an elderly hand, with a ring

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/back-3.jpg`, 684x1024 (original `originals/back-3.jpg`)
- Page: https://commons.wikimedia.org/wiki/File:The_hand_of_an_87-year-old_man.jpg
- Author: Szczebrzeszynski, own work, 2018-08-27
- Licence, quoted from the page: "I, the copyright holder of this work, release this work into the public domain. This applies worldwide." Metadata: "Public domain".
- Source size: 1829x2738. No crop.
- I saw: a close, tilted view of the back of an 87-year-old man's hand against a dark background, fingers together and pointing up-left, a thin gold band on the ring finger, deep wrinkles and a ridge of veins across the back of the hand. Four fingertips and the thumb are present, but the little finger's tip and the thumb sit right at the left frame edge, and the little finger is touching it. Light tan, weathered skin. This is the tightest framing in the set and the only elderly hand.

## hold-2: hand holding a flower

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/hold-2.jpg`, 678x1024 (original `originals/hold-2.jpg`)
- Page: https://commons.wikimedia.org/wiki/File:Red_flower_in_hand_(Unsplash).jpg
- Origin: https://unsplash.com/photos/ZTkcfldXhz0
- Author: Rohit Tandon (rohittandon), 2016-06-12
- Licence, quoted from the page: "This image is from Unsplash and was published prior to 5 June 2017 under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata: CC0.
- Source size: 3264x4928. No crop.
- I saw: a hand held palm-up, cupping a red-orange flower with a yellow and white petal, dark blurred woodland behind, forearm running off the bottom. Digits visible: the thumb (sharp, pointing right) and the base of one finger behind the flower. The flower hides the rest of the fingers, so this is not a five-digit example. Medium warm skin, no ring. Shallow depth of field, the wrist is soft.

## hold-3: hand holding a smartphone

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/hold-3.jpg`, 1024x683 (original `originals/hold-3.jpg`)
- Page: https://commons.wikimedia.org/wiki/File:Black_smartphone_in_hand_(Unsplash).jpg
- Origin: https://unsplash.com/photos/Fsl321ca52w
- Author: Dennis Cortés (cortes), 2016-10-09
- Licence, quoted from the page: "This image is from Unsplash and was published prior to 5 June 2017 under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata: CC0.
- Source size: 6000x4000. Resized only, no crop.
- I saw: a man's hand holding a black phone upright, back of the phone to the camera, a black watch band on the wrist, a dark sofa on the left and a plant on the right. The thumb is on the left edge of the phone and four fingertips wrap around the right edge, so all five digits are counted (the fingers' lower segments are behind the phone). Light skin with dark forearm hair. Sharp.

## hold-4: open hand holding a dried seed head

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/hold-4.jpg`, 1024x683 (original `originals/hold-4.jpg`)
- Page: https://commons.wikimedia.org/wiki/File:Dry_flower_in_hand_(Unsplash).jpg
- Origin: https://unsplash.com/photos/v-Ow2PhAOhU
- Author: Syd Wachs (videmusart), 2016-08-07
- Licence, quoted from the page: "This image is from Unsplash and was published prior to 5 June 2017 under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata: CC0.
- Source size: 4487x2992. Resized only, no crop.
- I saw: a very close view of a palm-up, partly curled hand holding a dried spiky seed head on a long stem, grass blurred behind, a thin pale band at the top-left wrist. The thumb arches across the top and four fingers curl in at the right and bottom, overlapping each other in perspective, so five digits are present but the fingers are stacked and I counted the tips with some effort. Light to medium skin. Hand fills the frame, wrist is cut at the left edge.

## relaxed-1: relaxed open hand, palm up

- File: `/Users/alcatraz627/Code/local-models/.claude/output/20261201-1436-hand-photos/relaxed-1.jpg`, 1024x785 (derived from `originals/relaxed-1-3000px-render.png`)
- Page: https://commons.wikimedia.org/wiki/File:Left_Hand_of_a_Female_Human.png
- Author: Lezlie Rewatch, own work, 2024-01-31
- Licence, quoted from the page: "I, the copyright holder of this work, hereby publish it under the following license: This file is made available under the Creative Commons CC0 1.0 Universal Public Domain Dedication." Metadata: CC0. The page describes it as the left hand of a woman in her early twenties, resting palm up on a white table.
- Source size: 11776x9024 (87.7 MB). The kept original is Commons' 3840x2943 render of it. No crop.
- I saw: a left hand lying palm up on a white surface, loosely curled, forearm coming in from the bottom-left. Thumb and four fingers all visible and separate, soft shadows on the right. Very pale, high-key exposure, low contrast, short unpolished nails. No jewellery. The hand is bright against a bright background, so the edges are soft.

## Rejected

Contact sheets of about 70 candidate files were looked at; the ones reached at full size and dropped:

- `hold-1` (Blueberry in hand, Unsplash, CC0, Marian Chinciusan), `rejected/hold-1-original.jpg`: palm-up hand with a blueberry, but it is shot with a very shallow focus and the fingers overlap in blur, so I could not count the digits.
- `relaxed-2` (Woman's Right Hand, CC0, Lezlie Rewatch), `rejected/relaxed-2.jpg` and `rejected/relaxed-2-3000px-render.jpg`: a curled hand seen from above, with a large soft forearm taking up the top half and fingers tucked under each other, so the digit count is unclear and the arm dominates.
- Hand-351277 (elderly hand, black and white): an arrow is drawn over the fingers.
- Hands of Mr. Henry Brooks, Yuriria Mexico, Adult hands, Hands.jpg: two hands clasped or overlapping in each.
- Wrinkled hand DSC01563: fingers cut off by the frame.
- Hands (Unsplash, candle), Coffee cup in woman's hands, Stone in hand, Acorns in hand: two hands in the frame.
- Injection on the back of hand: a drip and tape cover the hand. Hand holding crystal ball: heavy knitted glove.
- Mr hand 3 (Unsplash), Hand out hope (Unsplash): the lighting or paint tints the skin and the digits are partly lost against a busy background, so I left them out.
- CC BY, CC BY-SA and other attribution-licence photos were skipped on principle, including some good ones.

Gaps against the brief: only one dark-skinned hand and one elderly hand turned up under CC0, and both are single examples. A second dark-skinned back-of-hand photo would help; none passed.

## Summary table

| file | pose | digits visible | skin tone |
|---|---|---|---|
| `open-palm-1.jpg` | open palm to camera, fingers fanned | 5 of 5, fully | light-medium, warm beige |
| `open-palm-2.jpg` | open palm to camera, fingers wide (boy), black backdrop | 5 of 5, fully | pale, pink fingertips |
| `open-palm-3.jpg` | open hand reaching at the camera, foreshortened | 5 of 5, fully | dark brown |
| `back-1.jpg` | back of left hand resting on fabric | 5 of 5, fully | fair, pinkish |
| `back-2.jpg` | back of right hand flat on a wall | 5 of 5, fully | very fair, freckled wrist |
| `back-3.jpg` | back of elderly hand, ring on one finger | 5 present; little finger and thumb tips touch the left frame edge | light tan, weathered (age 87) |
| `hold-2.jpg` | palm-up hand cupping a flower | thumb and one finger only, the flower hides the rest | medium, warm |
| `hold-3.jpg` | hand gripping a smartphone | 5 of 5 (thumb and four fingertips; lower fingers behind the phone) | light |
| `hold-4.jpg` | palm-up, partly curled hand with a seed head | 5 present, fingers overlap in the curl | light-medium |
| `relaxed-1.jpg` | relaxed open hand, palm up, on a table | 5 of 5, fully | very pale, high-key |
