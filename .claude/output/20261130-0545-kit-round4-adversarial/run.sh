#!/bin/bash
# Launch the Imagine Kit stand-in server on port 6288 against this folder's own throwaway data.
# Usage: run.sh MODE   (MODE: base slow vslow fail missingk missingks noengine nokey)
OUT=/Users/alcatraz627/Code/local-models/.claude/output/20261130-0545-kit-round4-adversarial
export IMAGINE_KIT_FAKE=1
export IMAGINE_KIT_DATA="$OUT/data"
export IMAGINE_KIT_NET="$OUT/net-empty"
export HF_HOME="$OUT/hf-empty"
export OLLAMA_HOST="http://127.0.0.1:9"
case "$1" in
  slow)      export IMAGINE_KIT_FAKE_STEP_S=0.6 ;;
  vslow)     export IMAGINE_KIT_FAKE_STEP_S=2 ;;
  fail)      export IMAGINE_KIT_FAKE_FAIL=1; export IMAGINE_KIT_FAKE_STEP_S=0.6 ;;
  missingk)  export IMAGINE_KIT_FAKE_MISSING=klein; export IMAGINE_KIT_FAKE_STEP_S=0.6 ;;
  missingks) export IMAGINE_KIT_FAKE_MISSING=klein; export IMAGINE_KIT_FAKE_STEP_S=4 ;;
  noengine)  export IMAGINE_KIT_FAKE_NO_ENGINE=1; export IMAGINE_KIT_FAKE_MISSING=gemini,gpt ;;
  nokey)     export IMAGINE_KIT_FAKE_MISSING=gemini,gpt ;;
  *) ;;
esac
exec /Users/alcatraz627/Code/local-models/imagine-kit/.venv/bin/python /Users/alcatraz627/Code/local-models/imagine-kit/kit.py app --port 6288 --no-open
