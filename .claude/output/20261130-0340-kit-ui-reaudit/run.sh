#!/bin/bash
# Launch the Imagine Kit stand-in server on port 6287 against this folder's throwaway data.
# Usage: run.sh MODE [DATA_SUBDIR]
#   MODE: base slow fail missing missingk noengine lowram nokey remote remotecloud
OUT=/Users/alcatraz627/Code/local-models/.claude/output/20261130-0340-kit-ui-reaudit
export IMAGINE_KIT_FAKE=1
export IMAGINE_KIT_DATA="$OUT/${2:-data}"
export IMAGINE_KIT_NET="$OUT/net-empty"
export HF_HOME="$OUT/hf-empty"
export OLLAMA_HOST="http://127.0.0.1:9"
case "$1" in
  slow)        export IMAGINE_KIT_FAKE_STEP_S=0.6 ;;
  vslow)       export IMAGINE_KIT_FAKE_STEP_S=2 ;;
  fail)        export IMAGINE_KIT_FAKE_FAIL=1; export IMAGINE_KIT_FAKE_STEP_S=0.6 ;;
  missing)     export IMAGINE_KIT_FAKE_MISSING=klein,qwen,gemini,gpt; export IMAGINE_KIT_FAKE_STEP_S=1 ;;
  missingk)    export IMAGINE_KIT_FAKE_MISSING=klein; export IMAGINE_KIT_FAKE_STEP_S=0.6 ;;
  missingks)   export IMAGINE_KIT_FAKE_MISSING=klein; export IMAGINE_KIT_FAKE_STEP_S=4 ;;
  noengine)    export IMAGINE_KIT_FAKE_NO_ENGINE=1; export IMAGINE_KIT_FAKE_MISSING=gemini,gpt ;;
  noenginekey) export IMAGINE_KIT_FAKE_NO_ENGINE=1 ;;
  lowram)      export IMAGINE_KIT_FAKE_RAM_GB=4; export IMAGINE_KIT_FAKE_MISSING=gemini,gpt ;;
  nokey)       export IMAGINE_KIT_FAKE_MISSING=gemini,gpt ;;
  remote)      export IMAGINE_KIT_NET="$OUT/net-remote"; export IMAGINE_KIT_FAKE_NO_ENGINE=1 ;;
  *) ;;
esac
exec /Users/alcatraz627/Code/local-models/imagine-kit/.venv/bin/python /Users/alcatraz627/Code/local-models/imagine-kit/kit.py app --port 6287 --no-open
