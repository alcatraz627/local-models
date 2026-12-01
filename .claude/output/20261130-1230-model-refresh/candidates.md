# Model refresh candidates, 2026-11-30

These are leads from web search, not facts. Release dates, sizes and licences come from secondary write-ups, and each one is checked on its model card before any download. Search found nothing released in November 2026; the newest items are from August to October.

Disk today is 184 GB, in the band where a deletion is named before any download. The first deletion to name is the `Qwen-Image-2512` cache (54 GB), which no code uses. Next is `Qwen-Image` (49 GB): it has never finished a render here.

## Upgrades to slots we already have

| Slot | Now | Candidate | Why look | Check before pulling |
|---|---|---|---|---|
| Vision, small | minicpm-v4.6 (1.6 GB) | LFM2.5-VL-3B (Liquid, Aug 2026, MLX builds exist) | a small model with an official MLX build | licence; run the 44-case vision suite |
| Vision, small | minicpm-v4.6 | North Micro Vision 2.4B (Cohere, Aug 2026, Apache 2.0) | native-resolution input, which may help small detail such as fingers | MLX support not found |
| Image gen | klein 4B; Qwen-Image never finishes | HiDream-O1-Image-Dev 8B (MIT, May 2026) | reported as the top open-weight entry on the Artificial Analysis text-to-image board, and small enough to fit | mflux or MLX support; run the image eval |
| Image gen | klein 4B | FLUX.2 klein 9B | same family, likely a drop-in for mflux | does mflux support it; does it fix counts and hands |
| Image gen | Qwen-Image | Qwen-Image-2.1 (one outlet says open, Sep 2026) | generation and editing in one smaller model | unconfirmed; check the model card |
| Speech to text (hear) | parakeet-tdt-0.6b-v3, Qwen3-ASR-0.6B | NVIDIA Nemotron 3.5 Transcribe (Oct 2026, OpenMDW licence); IBM Granite Speech 5.0 2B (Oct 2026, Apache 2.0) | reported #1 and #2 on the Open ASR leaderboard | an MLX or Apple runtime for each; the hear audit's agreement checks |
| Who spoke when (hear) | sortformer 4-speaker | NVIDIA Nemotron 3 Diarization (Sep 2026, up to 8 speakers) | huddles often have more than 4 people | runtime on Apple silicon |
| Speech, all in one | separate ASR and diarizer | Mistral Voxtral Transcribe 2 (Feb 2026, Apache 2.0 for its real-time model) | transcribes and labels speakers in one model | which weights are open |
| Text and code | gemma4:26b, qwen3.6:35b-a3b | Qwen3.6-27B, dense | the most-recommended pick for a 64 GB Mac | measure against the current code tier; skip if no gain |

## Slots we do not have yet

| New slot | Candidate | What it would do for us |
|---|---|---|
| **Find and count by name** (segmentation) | Meta SAM 3 / 3.1; MLX ports exist, including a 5-bit build of 0.72 GB | Finds every instance of a named thing ("finger", "red circle", "person", "car") and returns masks. Masks can be counted, so the answer is a measurement, not a model's guess. This fits the repo's trust rule and attacks the eval's weakest checks: counts (A2, A3), "no people or cars" (N1), and possibly fingers. It is the strongest lead in this refresh. |
| **Document to text and tables** | GLM-OCR 0.9B (Feb 2026), LightOnOCR-2-1B (Apache 2.0) | Turns a scanned page or PDF into markdown with its tables. Apple Vision OCR reads words but not structure. |
| **One model for sound and sight** ("omni") | Qwen3.5-Omni (Mar 2026); open sizes unclear. The older Qwen3-Omni 30B-A3B is open. | One model that can listen to a recording and see slides together, for example a huddle with a screen share. Worth it only if the open weights fit and an Apple runtime exists. |

## Proposed order

1. SAM 3, as part of the vision plan's method trials (D5). It could be the measurement that the counts and hands checks lack.
2. Image gen: HiDream-O1-Image-Dev and klein 9B, run through the existing eval after the vision work. Prune `Qwen-Image-2512` first; prune `Qwen-Image` if a candidate beats it.
3. Speech: Nemotron 3.5 Transcribe, Granite Speech 5.0, Nemotron 3 Diarization, and Voxtral Transcribe 2 when the hear work starts.
4. Document reading (GLM-OCR or LightOnOCR-2) and the omni slot: proposals only, until someone has a task that needs them.

## Sources

- [LFM2.5-VL-3B](https://huggingface.co/blog/LiquidAI/lfm2-5-vl-3b) · [North Micro Vision](https://aiweekly.co/alerts/cohere-labs-debuts-north-micro-vision-24b-native-res-vlm)
- [HiDream-O1-Image-Dev](https://wavespeed.ai/blog/posts/hidream-o1-image-dev-pixel-unified-transformer/) · [Artificial Analysis open-weights text-to-image](https://artificialanalysis.ai/image/leaderboard/text-to-image/open-weights) · [Open-weight image model licences](https://invideo.io/blog/open-source-image-models-licenses/)
- [Nemotron promptable transcription](https://thenewstack.io/nvidia-nemotron-promptable-transcription/) · [Nemotron 3 Diarization](https://www.unite.ai/nvidia-releases-nemotron-3-diarization-open-weight-speaker-model/) · [Voxtral Transcribe 2](https://rits.shanghai.nyu.edu/ai/voxtral-transcribe-2-mistrals-open-real-time-speech-to-text/)
- [Best LLM for a 64 GB Mac](https://bestllmfor.com/best/mac-64gb/) · [Gemma 4 vs Qwen 3.5](https://www.mindstudio.ai/blog/gemma-4-vs-qwen-3-5-open-weight-comparison)
- [SAM 3 (Meta)](https://ai.meta.com/blog/segment-anything-model-3/) · [mlx-community/sam3-image](https://huggingface.co/mlx-community/sam3-image) · [manako/sam3-5bit](https://huggingface.co/manako/sam3-5bit)
- [GLM-OCR](https://rits.shanghai.nyu.edu/ai/glm-ocr-z-ais-0-9b-model-takes-the-top-spot-on-document-understanding-benchmarks/) · [LightOnOCR-2-1B](https://huggingface.co/blog/lightonai/lightonocr-2)
- [Qwen3.5-Omni](https://www.eweek.com/de/news/qwen3-5-omni-alibaba-multimodal-ai-launch/) · [Qwen3-Omni open weights discussion](https://brianlovin.com/hn/46219538)
