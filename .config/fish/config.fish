# Pi & non-interactive PATH
fish_add_path -P "$HOME/.pi/agent/bin"
if test -d "$HOME/.local/share/fnm/aliases/default/bin"
    fish_add_path -P "$HOME/.local/share/fnm/aliases/default/bin"
end

set -gx EDITOR nvim
set -gx VISUAL nvim

if status is-interactive
    # Set vi mode before CachyOS config so its !/$ bindings stay in insert mode.
    set -g fish_key_bindings fish_vi_key_bindings
    set -g pure_enable_single_line_prompt true

    if test -r /usr/share/cachyos-fish-config/cachyos-config.fish
        source /usr/share/cachyos-fish-config/cachyos-config.fish
    end

    if command -q fnm
        fnm env --use-on-cd --shell fish | source
    end

    function ff --description 'Fuzzy-find files and open them in $EDITOR'
        set -l files (fzf -m --preview='bat --color=always {}')
        if test (count $files) -gt 0
            $EDITOR $files
        end
    end

    # Smart Tab (ported from .zshrc):
    #   1st press -> accept the visible autosuggestion
    #   2nd press -> restore the typed prefix and start menu completion
    #   3rd+      -> cycle through completion matches
    set -g _smart_tab_original_buffer ''
    set -g _smart_tab_original_cursor 0
    set -g _smart_tab_accepted_buffer ''
    set -g _smart_tab_accepted_cursor 0
    set -g _smart_tab_restore_pending 0

    function _smart_tab_reset --on-event fish_prompt
        set -g _smart_tab_restore_pending 0
    end

    function _smart_tab
        if commandline --paging-mode
            set -g _smart_tab_restore_pending 0
            commandline --function complete
            return
        end

        set -l buf (string join \n -- (commandline --current-buffer))
        set -l cur (commandline --cursor)

        if test "$_smart_tab_restore_pending" -eq 1
            and test "$buf" = "$_smart_tab_accepted_buffer"
            and test "$cur" -eq "$_smart_tab_accepted_cursor"
            commandline --replace -- "$_smart_tab_original_buffer"
            commandline --cursor -- "$_smart_tab_original_cursor"
            set -g _smart_tab_restore_pending 0
            commandline --function suppress-autosuggestion complete
            return
        end

        set -g _smart_tab_restore_pending 0

        if commandline --showing-suggestion
            and test "$cur" -eq (string length -- "$buf")
            set -g _smart_tab_original_buffer "$buf"
            set -g _smart_tab_original_cursor "$cur"

            commandline --function accept-autosuggestion

            set -l accepted_buf (string join \n -- (commandline --current-buffer))
            set -l accepted_cur (commandline --cursor)
            if test "$accepted_buf" != "$buf"
                set -g _smart_tab_accepted_buffer "$accepted_buf"
                set -g _smart_tab_accepted_cursor "$accepted_cur"
                set -g _smart_tab_restore_pending 1
            end
            return
        end

        commandline --function complete
    end

    function _smart_tab_bind --on-variable fish_key_bindings
        if test "$fish_key_bindings" = fish_vi_key_bindings
            bind --mode insert tab _smart_tab
        else
            bind tab _smart_tab
        end
    end

    function fish_user_key_bindings
        _smart_tab_bind
    end

    _smart_tab_bind
end


# Added by Antigravity CLI installer
set -gx PATH "/home/zacb/.local/bin" $PATH
