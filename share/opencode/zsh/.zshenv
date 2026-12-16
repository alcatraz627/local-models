# Runs the owner's own zsh startup file, then puts PATH back in the order the session was given.
# The owner's file runs path_helper, which moves the system folders to the front. That hid the
# session's wrappers (ipc-bin) and picked macOS's Python 3.9 over the one the repos need.
_lm_path=$PATH
[[ -r $HOME/.zshenv ]] && . "$HOME/.zshenv"
# Folders the startup file added come after the given ones.
typeset -U PATH path
PATH=$_lm_path:$PATH
unset _lm_path
# An interactive or login zsh finds its other startup files where they always are.
[[ -o interactive || -o login ]] && unset ZDOTDIR
true
