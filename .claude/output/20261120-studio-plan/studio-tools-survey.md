# Survey of image-generation "studio" tools

Date: 2026-11-20. Purpose: input for designing the Imagine Kit UI. This is a survey of other tools, not a design.

## How to read this

- Every claim carries a source URL where I had one. A claim marked **UNVERIFIED** came from a secondary source, a search-result snippet I could not open, or a source that conflicts with another. Do not build on those without a second check.
- Fetch failures, so you know where the evidence is thin:
  - `docs.midjourney.com`, `help.openai.com` and `help-lb.openai.com` returned 403 to my fetcher. For Midjourney and ChatGPT I rely on quoted search-result snippets from those exact pages plus press write-ups. The URLs are real pages the search returned, but I did not read them in full.
  - `support.invoke.ai` did not resolve (DNS error), so Invoke's layer-type facts come from search snippets of those articles. Invoke v7 docs at `v7.invoke.ai` did load and are the main Invoke source.
  - `updates.midjourney.com` returned only a blog landing page.
- Not covered: **Freepik** (not searched, not obviously notable for this question) and **Recraft** beyond one inpainting snippet. **Leonardo Canvas Editor** has no official source in my results, only third-party descriptions.
- Product versions move quickly. Several docs show different menu labels for the same feature across versions (ChatGPT, Invoke, Midjourney). Treat button names as approximate.

## Quick comparison

| Tool | Where it runs | Iteration model | Region feedback | Reference roles | Best lesson for us |
|---|---|---|---|---|---|
| ComfyUI | local or Comfy Cloud | node graph, job history, assets | none native for beginners (graph-level) | graph nodes | App Mode: a simple face over a complex engine |
| A1111 / Forge | local | one page, tabs, PNG metadata | paint a mask in img2img | img2img source only | what a flat, settings-heavy page feels like |
| InvokeAI | local (hosted option exists) | projects, boards, queue, canvas staging | inpaint mask and regional guidance layers | global and regional reference images | staging area, queue rows, boards |
| Fooocus | local | one page, daily HTML log | paint a mask, type what goes there | up to 4 image prompts | "less than 3 clicks", Advanced checkbox |
| Draw Things | local on device, optional cloud | canvas | infinite canvas fill | LoRA, ControlNet (details thin) | explicit local versus cloud tiers |
| DiffusionBee | local | unclear | "Generative Fill" on selected regions | none documented | little documented; skip as a model |
| Krita AI Diffusion | local server or cloud | generation history inside Krita | selection becomes the edit area | reference and control layers | strength slider that renames the button |
| Midjourney web | cloud | feed, folders, editor | Erase and Vary Region, freehand or rectangle | Omni, Style, Moodboards | Conversational mode, Draft mode, folders |
| ChatGPT Images | cloud | one conversation per image, library | brush Select then describe in chat | uploads in chat | select-then-describe, plain wording |
| Gemini / Whisk | cloud | chat; Whisk is a three-slot remix | markup (draw on image), prompt optional | Whisk: subject, scene, style slots | Whisk's named slots, editable captions |
| Adobe Firefly | cloud | Boards, three-variation result sets | brush then prompt; three results | reference image, models | three variations with Keep, credit cost shown |
| Krea | cloud | Realtime canvas | canvas draw drives output | style references | live feedback, split input and output |
| Leonardo | cloud | generation history, canvas | brush mask and prompt (UNVERIFIED, third party) | style, content, character references with strength | named reference modes with strength |

---

## 1. ComfyUI

| Question | Finding |
|---|---|
| 1. Iteration | A workflow is a node graph you build or load. Dragging a saved PNG onto the canvas loads the workflow embedded in it, so an image carries its own recipe. Past runs sit in a Job History sidebar tab (All, Completed, Failed) and generated media in an Assets sidebar section. Job History is behind a setting (`Comfy.Queue.QPOV2`) and "on by default in nightly builds" per a Japanese docs page (UNVERIFIED for stable). Completed jobs can be reopened as a workflow or added back as a loader node, but the docs say they do not describe a one-click rerun. Sources: https://docs.comfy.org/get_started/first_generation , https://docs.comfy.org/interface/job-history , https://docs.comfy.org/interface/overview |
| 2. Source images | Handled as loader nodes inside the graph. Roles are whatever nodes you wire up. No library concept beyond Assets, which lists "preview, reuse, download, delete". Source: https://docs.comfy.org/interface/overview |
| 3. Region feedback | None built in for beginners in the docs I read. Masking is node-level. Not verified further. |
| 4. Queue and batch | Strongest of the local tools. A run bar sets a batch count, Run (Shift queues at front), a queue mode, cancel, and a live active-job count. The Job History tab shows running and queued counts, per-job cancel, and "Clear queue". Source: https://docs.comfy.org/interface/overview , https://docs.comfy.org/interface/job-history |
| 5. Compare | Not described in the pages I read. |
| 6. Model choice | Missing models produce a notice naming the file, with a Download button on Desktop (saves to the right folder) or a link to download and place by hand on manual installs. Comfy Cloud shows Import instead. Source: https://docs.comfy.org/get_started/first_generation . Local or cloud is two separate products (Comfy Local, Comfy Cloud), same App Mode on both. Source: https://blog.comfy.org/p/from-workflow-to-app-introducing |
| 7. Prompt help | Not covered in what I read. |
| 8. Onboarding | The main tutorial starts from a blank canvas, and a missing input reports "Required input missing" at run time. This is the hard case for non-technical people. The remedy ComfyUI shipped is **App Mode** (announced March 2026): the graph is replaced by "a clean, purpose-built interface: just the inputs your user needs", the author picks which node inputs and outputs are exposed, and a shareable URL lets a recipient run it without seeing the graph. It runs "on the same instance, against the same backend, using the same queue". In App Mode the bottom panel toggles queue and results views, and a "Cancel this run" button appears while running. Sources: https://blog.comfy.org/p/from-workflow-to-app-introducing , https://docs.comfy.org/interface/app-mode |

## 2. AUTOMATIC1111 / Forge

| Question | Finding |
|---|---|
| 1. Iteration | One page with tabs. Generation parameters are written into the PNG as a text chunk and appended to a CSV in the output folder. The Features page does not mention an in-app history view. Source: https://github.com/AUTOMATIC1111/stable-diffusion-webui/wiki/Features |
| 2. Source images | img2img takes one image, with resize modes ("Just resize", "Crop and resize"). No roles. Same source. |
| 3. Region feedback | "draw a mask over a part of the image, and that part will be in-painted"; masks can also be uploaded as black and white images. Same source. |
| 4. Queue and batch | Batch count is documented only inside Loopback; the page does not cover a queue. Prompt matrix (separate prompts with `\|`) produces every combination. X/Y/Z plot makes grids that vary parameters. Same source. |
| 5. Compare | X/Y/Z plot grids are the closest. No before and after slider documented. |
| 6. Model choice | Not covered in the page I read. |
| 7. Prompt help | Saved Styles dropdown beside the prompt. Same source. |
| 8. Onboarding | Third-party comparisons call A1111 the gentlest local UI for beginners (about 2 to 3 hours to basic competence versus 2 to 4 weeks for ComfyUI) and say Forge's UI is nearly identical. These are blog estimates, so UNVERIFIED as measurements. Source: https://www.local-llm.net/compare/comfyui-vs-automatic1111-vs-forge/ . The lesson here is negative: a single page of many numeric settings is learnable but not friendly. |

## 3. InvokeAI

The most mature open-source model for what we want. v7 docs are the main source.

| Question | Finding |
|---|---|
| 1. Iteration | v7 adds **Projects**: "a self-contained workspace" holding canvas layers, open workflows, panel layout, prompt history and Invoke routing, and its boards. Projects save automatically ("no Save button"), several can stay open, and generations keep running in the background with results routed to the project that started them. A project exports as one `.invk` file with media. Each project has an Inbox board where new results land. Source: https://v7.invoke.ai/users-guide/projects/introduction/ . Boards are polymorphic (images and videos together, by creation time), starring pins to top, optional virtual boards group by date. Source: https://invoke.ai/features/gallery/ . Context menu: "Send to Image to Image", "Remix Image" (settings except seed), "Use Prompt", "Use Seed", "Use All", which need generation metadata in the image. Same source. |
| 2. Source images | Each board has an Assets tab for uploaded external images, separate from generated images. Source: https://invoke.ai/features/gallery/ . Reference images have two scopes per Invoke support articles seen only as search snippets (UNVERIFIED in detail): a **Global Reference Image** influences the whole bounding box and sits under the prompt box; a **Regional Reference Image** is a layer you paint a mask on. Source: https://support.invoke.ai/support/solutions/articles/151000159340 . The v7 guide says reference images guide generation "by example instead of by words" and covers them briefly. Source: https://v7.invoke.ai/users-guide/image-generation/introduction/ |
| 3. Region feedback | Layer model: Raster, Control, **Inpaint Mask** ("a region that will be modified, preserving the rest"), **Regional Guidance** (prompt applied to a painted area). You can copy an inpaint mask into a new regional guidance layer so the same area carries its own prompt. Docs warn global guidance can overpower regional guidance. These layer descriptions are from support-article snippets I could not open: UNVERIFIED in detail. Source: https://support.invoke.ai/support/solutions/articles/151000096682-control-canvas . For non-technical users this is powerful but exposes layers, bounding boxes and masks directly. |
| 4. Queue and batch | A Queue panel on the right rail lists recent jobs: "cancel, retry, recall settings, or view the JSON". The Invoke button tooltip previews the job as "1 prompt x 4 iterations -> 4 generations". Front-of-queue submit exists. Dynamic prompts expand `{a\|b}` braces into one image per variation and preview the expanded prompts before generating. Sources: https://v7.invoke.ai/users-guide/image-generation/introduction/ , https://v7.invoke.ai/users-guide/image-generation/prompting-guide/ . "Auto-Assign Board on Click" lets you queue generations into different boards without waiting. Source: https://invoke.ai/features/gallery/ |
| 5. Compare | Canvas results go to a **staging area** "where you can compare the results and accept one onto the canvas as a new layer". Source: https://v7.invoke.ai/users-guide/image-generation/introduction/ . Pressing Z swaps the Preview into the center and back for quick checks. Source: https://v7.invoke.ai/users-guide/workbench/introduction/ . No slider documented in what I read. |
| 6. Model choice | Model picker at the top of the Generate panel; Model Manager for checkpoints, LoRAs and ControlNets; Flux, SDXL, SD 1.5 supported. The site markets "100% Local & Private", with hosted options listed separately. Source: https://invoke-ai.github.io/InvokeAI-7 . When a required component is missing, the Invoke button is disabled and its tooltip names the missing slot (for example "Generate needs a VAE for FLUX models"). Source: https://v7.invoke.ai/users-guide/image-generation/introduction/ |
| 7. Prompt help | Prompt templates wrap whatever you type ("never changes the text in your prompt box") with styles such as photography, concept art, anime. Also "Expand prompt" and "Image to prompt" tools exist, described only by pointer. Source: https://v7.invoke.ai/users-guide/image-generation/prompting-guide/ |
| 8. Onboarding | A four-step "Your first image" walkthrough: write a prompt, set Iterations, press Invoke, review. Layout presets: Compose (generate from text, preview in center) and Edit (canvas in center), switched with Alt+1 to Alt+4 without resetting panels. No dedicated first-run tour is described; there is a Launchpad link in the app menu. Source: https://v7.invoke.ai/users-guide/workbench/introduction/ |

## 4. Fooocus

| Question | Finding |
|---|---|
| 1. Iteration | Per-day `log.html` files beside the images, each entry showing the image and a table of its parameters, with a prompt to copy parameters back. This comes from copies of `private_logger.py` on Hugging Face forks, not official docs, so UNVERIFIED against the official repo. The README itself does not mention a history log. Sources: https://huggingface.co/spaces/awqwqwq/Fooocus/raw/main/modules/private_logger.py (search result, fork), https://raw.githubusercontent.com/lllyasviel/Fooocus/main/readme.md |
| 2. Source images | Image Prompt takes up to four images "as main or secondary prompts". With Advanced on, each gets a weight and a "Stop At" point. Everything sits under an "Input Image" checkbox below the prompt, with drag and drop. Source: https://techtactician.com/upscaling-outpainting-image-prompts-fooocus-webui-guide-part-3 |
| 3. Region feedback | "Inpaint or Outpaint": import an image, "draw over the area ... in which you want to generate a new object", type a description such as "red glasses" in the main prompt, click Generate. Guide says "the more accurate you are with drawing the mask, the better results." Ctrl+wheel resizes the brush; "Enable Advanced Masking Features" adds custom or auto masks. Same source. |
| 4. Queue and batch | Not documented in sources read. |
| 5. Compare | Not documented. |
| 6. Model choice | Presets switch in the browser (since 2.3.0); the README calls the tool "offline, open source, and free", and inpainting downloads a roughly 1.28 GB model on first use (search-result summary of the README, so UNVERIFIED on the size). Source: https://raw.githubusercontent.com/lllyasviel/Fooocus/main/readme.md |
| 7. Prompt help | An "offline GPT-2 based prompt processing engine" expands short prompts; a style system balances styles with prompt expansion. A **Describe** tool turns an uploaded image into a prompt ("Describe this Image into Prompt"). Sources: README and techtactician above. |
| 8. Onboarding | The README states the number of needed mouse clicks from download to first image is "strictly limited to less than 3", and extra controls hide behind an Advanced checkbox. This is the clearest stated beginner-first principle in the local tools. Source: README above. |

## 5. Draw Things (Mac, iPhone, iPad)

| Question | Finding |
|---|---|
| 1. Iteration | An infinite canvas for expanding and filling images. A version history is claimed by app-store style summaries but a hands-on review did not evaluate it, so **UNVERIFIED**. Sources: https://drawthings.ai/ , https://www.promptquorum.com/power-local-llm/draw-things-review |
| 2. Source images | LoRA import, ControlNet and "Try It On" are listed. Role-by-role reference handling is not documented in my sources. UNVERIFIED. |
| 3. Region feedback | Inpainting and outpainting run through the canvas. A 2024 guide says an inpainting model must be installed first. Source: https://www.promptquorum.com/power-local-llm/draw-things-review (secondary). |
| 4. Queue and batch | Not documented in sources read. |
| 5. Compare | Not documented. |
| 6. Model choice | Free edition: "generate images locally and privately on your own device" and "runs offline on all devices". Models are downloaded from the vendor's servers. Optional **Cloud Compute** needs a free account (sign in with Apple); paid tier raises limits. The only on-screen cloud indicator I found is a shield icon meaning Privacy Pass is active; the page does not say how the app shows local versus cloud. Sources: https://drawthings.ai/ , https://releases.drawthings.ai/p/privacy-pass-and-draw-things-cloud |
| 7. Prompt help | Not documented. |
| 8. Onboarding | Not documented in sources read. |

## 6. DiffusionBee

Thin evidence. The vendor page says "DiffusionBee runs 100% offline and lets you own your AI", names a "Generative Fill" tool ("add or remove objects in selected regions") and advertises training custom models. It does not mention history. Source: https://www.diffusionbee.com . Everything else I found came from AI-tool directories of uneven quality (https://sourceforge.net/projects/diffusion-bee.mirror/ and similar), so I am not reporting queue, compare, onboarding or prompt help for it. **UNVERIFIED** beyond the three points above.

## 7. Krita AI Diffusion plugin

| Question | Finding |
|---|---|
| 1. Iteration | "Preview results and browse previous generations and prompts at any time." New results show as a preview on the canvas and go into generation history where you can compare them. Apply (or double-click a thumbnail) adds the result "as a new layer on top of the layer stack". Sources: https://github.com/Acly/krita-ai-diffusion , https://docs.interstice.cloud/basics |
| 2. Source images | Reference images via IP-Adapter (style, composition, face) and control layers (Scribble, Line art, Canny, Pose, Depth, and others) attach to paint layers. v1.18 "regions" attach prompts, reference images and control layers to layers or groups, defined by the layer's alpha mask. Sources: https://github.com/Acly/krita-ai-diffusion , release notes at https://github.com/Acly/krita-ai-diffusion/releases |
| 3. Region feedback | A selection limits generation to the selected area. The same button changes meaning by context: at 100% strength with a selection it becomes **Fill** (inpainting). Context around the selection is chosen automatically and adjustable; feather and blend are settings. Sources: https://docs.interstice.cloud/basics , https://docs.interstice.cloud/selections |
| 4. Queue and batch | "Queue and cancel generation jobs while working on your image." Source: https://github.com/Acly/krita-ai-diffusion |
| 5. Compare | History thumbnails are compared against the canvas preview. No slider documented. |
| 6. Model choice | "Cloud generation is also available to get started quickly", or "run everything local"; install path is import plugin, then "click Configure to start local server installation or connect"; local needs a capable GPU (6 GB VRAM recommended). Source: https://github.com/Acly/krita-ai-diffusion |
| 7. Prompt help | Docs recommend control layers rather than text for precise composition or style. Source: https://docs.interstice.cloud/basics |
| 8. Onboarding | "Strong Defaults" and "a streamlined UI" are claimed. It is a painter's tool inside Krita, so it assumes familiarity with layers. Source: README above. |

Design note worth keeping: **Strength below 100% turns Generate into Refine**, so one slider chooses between "redo" and "tweak" and the button says which. Source: https://docs.interstice.cloud/basics

## 8. Midjourney (web)

Primary pages 403 to my fetcher; claims below are from the quoted search snippets of those pages and from press, so treat exact labels as approximate.

| Question | Finding |
|---|---|
| 1. Iteration | Web "Create" and "Organize" pages with folders. A changelog adds a collapsible folder tree and creating images directly inside folders; drag-and-drop filing is from a third-party guide. Sources: https://docs.midjourney.com/hc/en-us/articles/33329462451469 (Organizing Your Creations, snippet), https://updates.midjourney.com/new-tools-for-organization/ (snippet), https://geekycuriosity.substack.com/p/midjourney-organizing-your-images |
| 2. Source images | Drag an image into the prompt bar into a labeled **omni-reference** area; strength is `--ow` from 0 to 1000, default 100; costs 2x GPU time; not compatible with Fast, Draft or Conversational modes. Works with Personalization, Moodboards, stylize and Style References. Source: https://docs.midjourney.com/hc/en-us/articles/36285124473997 (Omni Reference, snippet). |
| 3. Region feedback | The web editor merges "reframe, repaint, vary region, pan, and zoom into one interface". Vary Region on web is called **Erase**, with freehand or rectangle selection. **Retexture** restyles the whole image while preserving structure. Sources: https://docs.midjourney.com/docs/vary-region (snippet), https://the-decoder.com/midjourney-has-a-new-web-editor-and-expanded-access-to-its-website . The claim that Vary Region works best at 20 to 50 percent of the image is from Nerdschalk only (UNVERIFIED): https://nerdschalk.com/?p=401060 |
| 4. Queue and batch | **Draft Mode**: a cheap fast prototype; in V8.1 one Draft prompt makes a batch of 24 images at 512 x 512 for 0.4 GPU minutes. Source: https://docs.midjourney.com/hc/en-us/articles/35577175650957 (Draft & Conversational Modes, snippet). |
| 5. Compare | Not documented in what I read. |
| 6. Model choice | Cloud only. Versions (V7, V8.x) are chosen by parameter or setting; the Vary Region + Remix page is internally inconsistent about which version it uses, so UNVERIFIED. The editor required a number of Discord images at launch ("alpha"), per the-decoder article (dated, may be lifted). Sources above. |
| 7. Prompt help | **Conversational Mode**: "describe your ideas and images in normal, conversational language to an AI that will write prompts for you", turned on from the Imagine bar; voice mode requires Draft. Same Draft & Conversational page. |
| 8. Onboarding | Not documented in sources read. The prompt bar carries separate toggles for Personalization, Draft, Conversational and voice per a 2025 update (UNVERIFIED snippet): https://updates.midjourney.com/editor-improvements-a/ |

## 9. ChatGPT image editing

Help-center pages 403 to my fetcher; findings are from search-quoted help text.

| Question | Finding |
|---|---|
| 1. Iteration | Everything lives in a conversation; editing an image does not remove the original; opening an image's original chat reopens that conversation. Images are saved in a Library; newer sources describe an **Images tab** with presets that replaces or sits beside it (sources conflict: DataCamp says the tab replaces the library, OpenAI help still describes images being saved under Images). Sources: https://learnprompting.org/blog/guide-openai-chatgpt-image-library , https://www.datacamp.com/blog/chatgpt-images , https://www.techradar.com/ai-platforms-assistants/chatgpt/chatgpt-images-just-got-a-major-upgrade-and-it-could-change-how-we-all-create |
| 2. Source images | Uploaded in chat, no role system. Not a library of references. |
| 3. Region feedback | Editor: "Select Select to use the selection tool and highlight the part of the image you want to edit. Use the slider to change the size ... use Undo and Redo ... select Next. In the conversation panel, describe the changes." The help center also warns "Highlights are not always precise, and edits may extend beyond the area you selected", and says you can skip the tool and name the area in text. Source: https://help.openai.com/en/articles/9055440-editing-your-images-with-dall-e (snippet) |
| 4. Queue and batch | A source mentions generating multiple images at once (https://www.gizbot.com/amphtml/how-to/how-to-use-chatgpt-images-try-presets-and-generate-multiple-images-at-once-121663.html), secondary, UNVERIFIED. |
| 5. Compare | Not documented. |
| 6. Model choice | Cloud only, no choice in the editor I could verify. Model naming in sources conflicts (Images 2.5 vs GPT Image 1.5): UNVERIFIED which is current. |
| 7. Prompt help | The chat model itself interprets plain language; a "Try a Style" menu offers one-click style transforms without writing a prompt (TechRadar link above, UNVERIFIED on exact wording). |
| 8. Onboarding | The Images tab presets and filters "without the need for written prompts" (TechRadar link above). |

## 10. Google Gemini image editing and Whisk

| Question | Finding |
|---|---|
| 1. Iteration | Gemini: "intuitive, multi-step editing"; edit images you upload or ones Gemini made. Source: https://blog.google/products/gemini/image-editing/ . To edit: "go to Library, select an image, click Chat under it, enter your prompt." Source: https://support.google.com/gemini/answer/14286560?p=b_gen_img |
| 2. Source images | Gemini: upload several images and ask for a new image from them; Nano Banana 2 accepts multiple references, the Lite model does not. Same help page. **Whisk**: three named slots, "one for the subject, one for the scene and another image for the style". Gemini writes a caption for each image and Imagen 3 generates from the captions. Whisk keeps the "essence, not an exact replica". Source: https://blog.google/technology/google-labs/whisk/ |
| 3. Region feedback | A Markup tool: draw or annotate on an image and prompt (prompt optional). Reported as rolling out in December 2025 by Tom's Guide, and a pre-launch APK teardown said Gemini infers intent from a circle alone. These are press reports, not Google docs, and the Gemini help page I read did not mention markup, so **UNVERIFIED** as official. Sources: https://www.tomsguide.com/ai/ai-image-video/nano-banana-now-lets-you-draw-prompts-directly-on-your-photos-sam-altman-is-going-to-hate-this , https://www.androidauthority.com/gemini-image-markup-3609374/ |
| 4. Queue and batch | Whisk: generate many variations and download the ones you like ("rapid visual exploration, not pixel-perfect edits"). Source: Whisk blog above. |
| 5. Compare | Not documented. |
| 6. Model choice | Cloud only. Daily quota applies; with a Google AI plan "Redo with Pro" regenerates with a stronger model from the More menu. Images carry an invisible SynthID watermark; a visible one was being tested. The help page does not say where images are processed. Sources: help page above, https://blog.google/products/gemini/image-editing/ |
| 7. Prompt help | Gemini help suggests starting with words like draw, generate or create and describing style, subject, action and setting, and offers templates on the Images page. Whisk: "we let you view and edit the underlying prompts at any time" (the captions). Sources: help page, Whisk blog. Whisk's current availability: UNVERIFIED (one source claims it moved into Flow). |
| 8. Onboarding | Templates on the Images page; Whisk's three slots give a no-text starting point. Sources above. |

## 11. Adobe Firefly

| Question | Finding |
|---|---|
| 1. Iteration | **Firefly Boards** is the multi-asset, moodboard-style surface with per-asset model selection and real-time collaboration, per Adobe and trade coverage. Sources: https://news.adobe.com/en/gb/news/2025/06/adobe-firefly-revolutionizes-creative-ideation-new-mobile-app , https://www.designboom.com/design/adobe-firefly-boards-reimagines-moodboarding-creative-professionals-09-29-2025/ |
| 2. Source images | A reference image "will guide the look and feel of your generated output" (search snippet of Adobe help). Structure and Style Reference exist for Adobe models; whether they work with partner models in Boards is UNVERIFIED. Source: https://helpx.adobe.com/firefly/using/add-objects-in-an-image.html (snippet) |
| 3. Region feedback | Generative Fill: choose Remove or Insert, brush over the area ("the checkerboard overlay shows where new content will appear"), adjustable brush size, hardness and opacity, `[` and `]` resize the brush, type a description for Insert. Source: https://www.adobe.com/learn/firefly/web/remove-content-generative-fill |
| 4. Queue and batch | Every fill returns **three generations**, cycled with an arrow; **Keep** commits one; **More** makes three additional. Same source. |
| 5. Compare | Cycle through the three results over the original; no slider documented in the tutorial. Same source. |
| 6. Model choice | Dropdown to pick Adobe's own or partner models (OpenAI, Google, Runway, and others). Content Credentials mark which was used. Adobe says its "commercially safe" position applies to its own models, and Creative Bloq criticises that the distinction is not clear at the point of generation. Hovering the credit indicator beside the Fill button shows credits per generation. Sources: https://news.adobe.com/en/gb/news/2025/06/adobe-firefly-revolutionizes-creative-ideation-new-mobile-app , https://www.creativebloq.com/ai/adobe-claims-its-ai-tools-are-commercially-safe-but-its-latest-move-says-otherwise |
| 7. Prompt help | I found nothing on a prompt-enhance toggle in Firefly. Not covered. |
| 8. Onboarding | Tutorial path: Image, then Generative fill, upload, pick a tool. The Remove tool needs no prompt at all. Source: Adobe learn page above. |

## 12. Krea

| Question | Finding |
|---|---|
| 1. Iteration | The docs I read present Image, Video, Realtime, Enhancer, Edit and Training as separate tools and do not describe assets, history or projects, so those are UNVERIFIED. Source: https://www.krea.ai/docs/get-started/what-is-krea |
| 2. Source images | Style references, aspect ratios and sketches in Image; Training uploads your own images for a custom model with a keyword. Same source. |
| 3. Region feedback | "Edit": "canvas-based tool for precisely modifying, blending, and expanding images". Details not documented in the page read. |
| 4. Queue and batch | Realtime has a Seed button that "generates a new variation of the current output", the closest thing to exploring alternatives. Source: https://www.krea.ai/docs/features/realtime |
| 5. Compare | Realtime is split: canvas input on the left, live output on the right, updating as you type, move sliders or reposition shapes. Docs do not describe side by side compare or whether earlier results are kept. Same source. |
| 6. Model choice | A Model button picks the generator; Krea 1 plus third-party models from Google, OpenAI, Runway and others. Sources: both Krea pages above. The sub-50 ms speed claim is from third-party sites only, UNVERIFIED. |
| 7. Prompt help | Not documented. |
| 8. Onboarding | Not documented. |

## 13. Leonardo

| Question | Finding |
|---|---|
| 1. Iteration | Generation History appears beside Image Guidance in Legacy Mode (docs). Newer UI details not verified. Source: https://intercom.help/leonardo-ai/en/articles/8497988-image-guidance |
| 2. Source images | Strongest part. Named modes: **Style Reference** (up to 4 images on Phoenix and SDXL, 1 on Flux, with an Influence slider per image), **Content Reference** (carries over "general shapes and details", not colours or textures), **Character Reference** (single image, likeness), plus structural options (Depth, Edge, Sketch, Pose, and others) where "unsupported options are greyed out". Each has Low, Mid, High (Style up to Max) strength. You can upload, "select an existing uploaded image", or pick one generated on Leonardo. Source: same intercom article. |
| 3. Region feedback | Canvas Editor with brush mask, prompt and outpaint is described only by third-party guides: UNVERIFIED. https://jackrighteous.com/en-gb/blogs/ai-art-visuals-creatives/leonardo-ai-for-creators |
| 4. Queue and batch | Not documented in sources read. |
| 5. Compare | Not documented. |
| 6. Model choice | Reference availability varies by base model, hence the greyed-out options. Same source. |
| 7. Prompt help | An "Improve Prompt" API endpoint exists (200 character limit), and a community manual describes an Auto, On, Off control in the prompt box. The UI part is UNVERIFIED. Source: https://docs.leonardo.ai/docs/generate-enhanced-prompts |
| 8. Onboarding | Not documented in sources read. |

## 14. Recraft (notable, one finding only)

Inpainting flow per Recraft docs (search snippet; the page itself 404'd to me): select an image on the canvas, click the Edit area button, choose Lasso, Brush, Area or Wand, and highlight the part to change. A newer Studio page says inpainting is only in the "old interface" behind a toggle, so the UI is in flux. Custom styles are made by uploading reference images and become a reusable style selectable above the prompt field. Sources: https://docs.recraft.ai/using-recraft/frames/inpainting , https://www.recraft.ai/docs/recraft-studio/styles/overview.md . Everything else about Recraft is UNVERIFIED.

---

# Patterns worth taking

Ranked by how much they help a non-technical person using a single-user local tool.

1. **A simple face over a complex engine (ComfyUI App Mode).** The graph stays, but the user sees "just the inputs your user needs" and a Run button, on the same queue and backend. Why it works: complexity is hidden, not removed, so power users lose nothing. For us the whole product should be this face. Sources: https://blog.comfy.org/p/from-workflow-to-app-introducing , https://docs.comfy.org/interface/app-mode

2. **Select, then describe, in plain words (ChatGPT, Firefly).** A brush, a size slider, undo and redo, then "describe the change". No mask, layer or strength vocabulary. ChatGPT also admits the selection may be imprecise and lets you skip it by naming the area in text. Why it works: the user's mental model is "this bit, change it to that". Sources: https://help.openai.com/en/articles/9055440-editing-your-images-with-dall-e , https://www.adobe.com/learn/firefly/web/remove-content-generative-fill

3. **Always return a small set and make the user Keep one (Firefly).** Three results per fill, an arrow to cycle, Keep to commit, More for three further. Why it works: a bad single result feels like failure while a set of three feels like choice; Keep makes committing explicit, so nothing silently overwrites the original. Source: https://www.adobe.com/learn/firefly/web/remove-content-generative-fill . Invoke's canvas staging area is the same idea ("compare the results and accept one"): https://v7.invoke.ai/users-guide/image-generation/introduction/

4. **Named reference roles with a strength choice (Leonardo, Whisk).** Leonardo: Style, Content, Character, each with Low, Mid, High; Whisk: three fixed slots (subject, scene, style). Why it works: the user chooses what the reference is for instead of hoping the model guesses, and unsupported combinations are greyed out rather than failing. Sources: https://intercom.help/leonardo-ai/en/articles/8497988-image-guidance , https://blog.google/technology/google-labs/whisk/

5. **Show what the system understood and let the user edit it (Whisk captions, Fooocus Describe).** Whisk shows the model-written caption of each reference and lets you "view and edit the underlying prompts at any time". Fooocus turns an image into a prompt. Why it works: it makes a model's hidden interpretation visible and correctable, which is the cheapest feedback loop for someone who cannot write prompts. Sources: https://blog.google/technology/google-labs/whisk/ , https://techtactician.com/upscaling-outpainting-image-prompts-fooocus-webui-guide-part-3

6. **A visible, cancellable queue with a plain job preview (Invoke, ComfyUI).** Invoke's button tooltip says "1 prompt x 4 iterations -> 4 generations"; its queue lists recent jobs with cancel, retry and recall settings; ComfyUI shows running and queued counts and a badge when the panel is closed. Why it works: you can submit more work without waiting and always see what is pending. Sources: https://v7.invoke.ai/users-guide/image-generation/introduction/ , https://docs.comfy.org/interface/job-history

7. **Projects that keep everything for one idea, autosaved (Invoke v7).** A project holds boards, prompt history, canvas layers and layout; "no Save button"; generations continue in the background and land in the project that started them. An Inbox board catches new results. Why it works: it matches how people think ("my birthday card") and removes the save decision. Source: https://v7.invoke.ai/users-guide/projects/introduction/

8. **Recall from any image: use prompt, use seed, remix (Invoke gallery context menu; Fooocus log; ComfyUI embedded workflow).** "Remix Image" reloads settings except the seed; "Use Prompt", "Use Seed", "Use All" are separate. Why it works: every past image is a restart point, which is what threads and branching need. It depends on storing generation metadata with each image. Sources: https://invoke.ai/features/gallery/ , https://docs.comfy.org/get_started/first_generation

9. **One control that changes meaning with context, and the button says so (Krita).** Strength below 100 percent turns Generate into Refine; a selection at 100 percent turns it into Fill. Why it works: the user adjusts one thing and the label tells them which operation will run, so there is no mode switch to learn. Source: https://docs.interstice.cloud/basics

10. **A cheap draft lane before the expensive one (Midjourney Draft, Krea Realtime).** Draft makes a batch quickly at low cost (24 images at 512 x 512 in V8.1); Realtime updates as you type. Why it works: exploring is fast and spending is deliberate. For a local model, a low-step preview run is the equivalent. Sources: https://docs.midjourney.com/hc/en-us/articles/35577175650957 , https://www.krea.ai/docs/features/realtime

11. **Conversational prompt writing (Midjourney Conversational Mode, Fooocus GPT-2 expansion, Invoke templates).** The user describes what they want in ordinary language and the tool writes the prompt or wraps it with a style. Invoke's templates "never change the text in your prompt box" so the user's words stay visible. Why it works: removes prompt jargon without hiding what was sent. Sources: https://docs.midjourney.com/hc/en-us/articles/35577175650957 , https://v7.invoke.ai/users-guide/image-generation/prompting-guide/ , https://raw.githubusercontent.com/lllyasviel/Fooocus/main/readme.md

12. **Disclose cost and where the work happens at the point of action (Firefly credit indicator, Invoke disabled-button tooltip, Draw Things tiers).** Firefly shows credit cost on hover beside Fill; Invoke's disabled Invoke button names the missing piece; Draw Things separates "local and private" from optional Cloud Compute. Why it works: the user is never surprised by cost, blocking or data leaving the machine. Gap worth noting: none of the tools I verified shows a per-image "processed here" badge, and Creative Bloq specifically criticises Adobe for burying which model was used. Sources: https://www.adobe.com/learn/firefly/web/remove-content-generative-fill , https://v7.invoke.ai/users-guide/image-generation/introduction/ , https://drawthings.ai/ , https://www.creativebloq.com/ai/adobe-claims-its-ai-tools-are-commercially-safe-but-its-latest-move-says-otherwise

Also noted, lower rank: Fooocus's "less than 3 clicks to first image" and Advanced checkbox as a stated beginner principle (https://raw.githubusercontent.com/lllyasviel/Fooocus/main/readme.md); Midjourney folders and drag-and-drop filing for organising (UNVERIFIED detail).

# Patterns to avoid

- **A blank canvas as the first screen (ComfyUI).** The main tutorial starts empty and errors read "Required input missing". Source: https://docs.comfy.org/get_started/first_generation
- **Exposing mask, layer, bounding-box and regional-guidance vocabulary (Invoke canvas, Krita regions).** Powerful, but the words belong to painters. Invoke's own docs warn global guidance can overpower regional guidance. Source: https://support.invoke.ai/support/solutions/articles/151000096682-control-canvas (snippet)
- **Numeric knobs as the main surface (A1111 batch count, seeds, X/Y/Z plots).** Works for experts; there is no verified plain-language framing in the Features page. Source: https://github.com/AUTOMATIC1111/stable-diffusion-webui/wiki/Features
- **History hidden behind a setting or a log file.** ComfyUI's job history is off unless `Comfy.Queue.QPOV2` is enabled (on by default only in nightly per one page); Fooocus's history is a per-day HTML file. Sources: https://docs.comfy.org/interface/job-history , huggingface fork link above.
- **Settings that silently do nothing in combination.** Midjourney Omni Reference is incompatible with Fast, Draft and Conversational modes; Leonardo's options depend on the base model (it at least greys them out). Prefer disabling with a reason. Sources: https://docs.midjourney.com/hc/en-us/articles/36285124473997 (snippet), https://intercom.help/leonardo-ai/en/articles/8497988-image-guidance
- **Selection tools that promise precision they do not deliver.** ChatGPT's help says edits "may extend beyond the area you selected". If the model cannot honour the mask, say so in the UI rather than leaving the user to discover it. Source: https://help.openai.com/en/articles/9055440-editing-your-images-with-dall-e (snippet)
- **Interface and feature churn without a stable name.** Recraft inpainting moved to an "old interface" toggle; ChatGPT's Library versus Images tab and model names conflict across sources; Invoke removed and restored Cancel and Clear All. Users cannot follow docs that do not match the screen. Sources: https://www.recraft.ai/docs/recraft-studio/frames/inpainting.md , the ChatGPT links above, https://invoke.ai/releases/
- **Unclear provenance of which model made an image.** Adobe's critics say the commercially-safe distinction is not clear at generation time. Source: https://www.creativebloq.com/ai/adobe-claims-its-ai-tools-are-commercially-safe-but-its-latest-move-says-otherwise
- **Gated or fragmented onboarding.** Midjourney's web editor was gated behind a count of Discord images at launch (may have changed), and Krea's docs present its tools as separate features without explaining how they connect. Sources: https://the-decoder.com/midjourney-has-a-new-web-editor-and-expanded-access-to-its-website , https://www.krea.ai/docs/get-started/what-is-krea

## Gaps to close if the team wants more evidence

- A hands-on look at Midjourney web and ChatGPT Images (their help pages were not fetchable by me). The select-then-describe and Vary Region flows are worth watching live.
- Draw Things and DiffusionBee in-app screens: official docs were too thin to report history, queue or onboarding.
- How API keys are set up for a non-technical person: none of the sources I read documents key entry flows for these tools. Cloud tools use accounts and credits; local tools use downloads. UNVERIFIED for any key-paste UX.
- Before-and-after sliders: no source I read documents one in any of these tools. Compare, where it exists, is cycling through results or a history thumbnail strip. This may be a real gap in the field rather than a gap in my reading.
