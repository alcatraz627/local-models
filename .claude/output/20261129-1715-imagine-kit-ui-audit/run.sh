#!/bin/bash
# Launch the Imagine Kit stand-in server on port 6285 against a throwaway data folder.
# Usage: run.sh MODE   where MODE is one of: base slow fail missing noengine lowram nokey remote
OUT=/Users/alcatraz627/Code/local-models/.claude/output/20261129-1715-imagine-kit-ui-audit
export IMAGINE_KIT_FAKE=1
export IMAGINE_KIT_DATA="${DATA_DIR:-$OUT/data}"
export IMAGINE_KIT_NET="$OUT/net-empty"
export HF_HOME="$OUT/hf-empty"
export OLLAMA_HOST="http://127.0.0.1:9"
case "$1" in
  slow)     export IMAGINE_KIT_FAKE_STEP_S=2 ;;
  fail)     export IMAGINE_KIT_FAKE_FAIL=1; export IMAGINE_KIT_FAKE_STEP_S=0.5 ;;
  missing)  export IMAGINE_KIT_FAKE_MISSING=klein,qwen,gemini,gpt; export IMAGINE_KIT_FAKE_STEP_S=1 ;;
  missingk) export IMAGINE_KIT_FAKE_MISSING=klein,qwen; export IMAGINE_KIT_FAKE_STEP_S=1 ;;
  noengine) export IMAGINE_KIT_FAKE_NO_ENGINE=1; export IMAGINE_KIT_FAKE_MISSING=gemini,gpt ;;
  lowram)   export IMAGINE_KIT_FAKE_RAM_GB=8; export IMAGINE_KIT_FAKE_MISSING=gemini,gpt ;;
  ram32)    export IMAGINE_KIT_FAKE_RAM_GB=32 ;;
  nokey)    export IMAGINE_KIT_FAKE_MISSING=gemini,gpt ;;
  remote)   export IMAGINE_KIT_NET="$OUT/net-remote"; export IMAGINE_KIT_FAKE_NO_ENGINE=1 ;;
  *) ;;
esac
exec /Users/alcatraz627/Code/local-models/imagine-kit/.venv/bin/python /Users/alcatraz627/Code/local-models/imagine-kit/kit.py app --port 6285 --no-open
