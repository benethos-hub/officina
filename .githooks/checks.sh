# The checks that the hooks of this folder share. A hook reads this file
# with a dot. Each check gets a text, prints what it refuses and sets
# fail.
#
# Example in a doc/test:  end the line with "pragma: allowlist secret"

hook=${0##*/}
fail=0
note() {
    printf '%s: %s\n' "$hook" "$1" >&2
    fail=1
}

# 1. Files that never belong in the repository, as .gitignore names
#    them: a .env other than an example, anything in a folder secrets/
#    or backups/ but .gitkeep, the local settings of the coding
#    assistant, databases and key files anywhere. Then a key or a
#    password in a file of its own. A name counts in any case, since
#    Windows finds a folder Secrets/ under secrets/ as well.
#
# check_names <names, one in a line>
check_names() {
    forbidden=$(
        printf '%s\n' "$1" | while IFS= read -r file; do
            path=$(printf '%s' "$file" | tr '[:upper:]' '[:lower:]')
            case "$path" in
                .gitkeep | */.gitkeep) ;;
                secrets/* | */secrets/*) printf '%s\n' "$file" ;;
                backups/* | */backups/*) printf '%s\n' "$file" ;;
                .claude/settings.local.json | */.claude/settings.local.json)
                    printf '%s\n' "$file" ;;
                # The rest by its name alone.
                *)
                    case "${path##*/}" in
                        *.env.example) ;;
                        *.env | .env.* | .envrc | .netrc | .pgpass)
                            printf '%s\n' "$file" ;;
                        # A database and a dump of one.
                        *.db | *.db-* | *.db.* | *.sqlite* | *.dump | *dump*.sql)
                            printf '%s\n' "$file" ;;
                        *.token.json | client_secret*.json) printf '%s\n' "$file" ;;
                        *.pem | *.key | *.p12 | *.pfx | *.jks | *.keystore)
                            printf '%s\n' "$file" ;;
                        id_rsa | id_ed25519 | id_ecdsa | id_dsa) printf '%s\n' "$file" ;;
                        # A name with a dot is that of a source or a text.
                        *.*) ;;
                        *_key | *_password) printf '%s\n' "$file" ;;
                    esac
                    ;;
            esac
        done
    )
    if [ -n "$forbidden" ]; then
        note "these files hold settings, keys or state of a deployment:"
        printf '%s\n' "$forbidden" | sed 's/^/  /' >&2
    fi
}

# 2. Credentials inside the lines, whatever the file is called.
#
# What the providers hand out, by its prefix: a key of a model provider
# or of a model gateway, a token of GitLab, AWS, PyPI, GitHub and
# Slack, a Google client secret, access token, refresh token and API key,
# a Microsoft client secret, a key of Stripe. Then what a developer's
# machine holds besides. The common package has a table of these forms for
# the memory of the agents, in forms_of_secrets. A test holds that the
# hook knows each form of that table.
credential='sk-ant-[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9_-]{20,}'
credential="$credential|gl(pat|rt|dt|ptt|cbt)-[A-Za-z0-9_-]{16,}|(AKIA|ASIA)[0-9A-Z]{16}"
# A token of PyPI, which begins with the name of its server.
credential="$credential|pypi-AgE[A-Za-z0-9_-]{16,}"
# A token that the server of Officina makes for a program.
credential="$credential|ofct_[A-Za-z0-9_-]{16,}"
credential="$credential|GOCSPX-[A-Za-z0-9_-]{16,}"
credential="$credential|ya29\\.[A-Za-z0-9_-]{20,}"
credential="$credential|1//0[A-Za-z0-9_-]{30,}"
credential="$credential|AIza[A-Za-z0-9_-]{35}|AQ\\.[A-Za-z0-9_-]{40,}"
credential="$credential|(xox[aboprs]|xapp-[0-9])-[A-Za-z0-9-]{10,}"
credential="$credential|[sr]k_(live|test)_[A-Za-z0-9]{16,}|whsec_[A-Za-z0-9]{16,}"
credential="$credential|[A-Za-z0-9_~.-]{3}[0-9]Q~[A-Za-z0-9_~.-]{30,}"
credential="$credential|Bearer [A-Za-z0-9._-]{16,}"
credential="$credential|gh[pousr]_[A-Za-z0-9]{16,}"
credential="$credential|github_pat_[A-Za-z0-9_]{20,}"
# A token of a registry for models or packages, a key of a service that
# sends mail and one of a storage in the cloud.
credential="$credential|hf_[A-Za-z0-9]{30,}|npm_[A-Za-z0-9]{36}"
credential="$credential|dckr_pat_[A-Za-z0-9_-]{20,}"
credential="$credential|SG\\.[A-Za-z0-9_-]{16,}\\.[A-Za-z0-9_-]{16,}"
credential="$credential|AccountKey=[A-Za-z0-9+/=]{40,}"
# A seed of NATS: S, the kind of its owner, then base32.
credential="$credential|S[UAONC][A-Z2-7]{54,}"
credential="$credential|BEGIN (RSA |OPENSSH |EC |DSA |PGP |ENCRYPTED )?PRIVATE KEY"
# A basic authorization, the secret of a second factor as an otpauth
# link, and a URL with a password.
credential="$credential|Basic [A-Za-z0-9+/=]{16,}"
credential="$credential|otpauth://[a-z]+/[^[:space:]\"']*secret=[A-Z2-7]{16,}"
credential="$credential|[a-z][a-z0-9+.-]*://[^[:space:]/:@\"']*:[^[:space:]/@\"']{8,}@"
# A JSON web token, a token given to an API in another scheme, and the
# user of curl.
credential="$credential|eyJ[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}"
credential="$credential|Authorization: (Token|ApiKey) [A-Za-z0-9._-]{8,}"
credential="$credential|curl .*-u [\"']?[^[:space:]:\$\"'<>]+:[^[:space:]\$\"'<>]{8,}"
# The scheme of a header in any case, then a value with a digit, and an
# address with a token in place of a user. with_digit and with_both ask
# for the digit and for the letter, which a word seldom has both of. One
# with a bracket or a $ is a template.
header='(^|[^A-Za-z0-9_])(bearer|basic|token|apikey) [A-Za-z0-9._+/=-]{16,}'
with_digit() { grep -aE ' [^ ]*[0-9]'; }
address_with_token="[a-z][a-z0-9+.-]*://[^[:space:]/:@\"'{}\$<>]{16,}@"
with_both() { grep -aE '://[^@]*[0-9]' | grep -aE '://[^@]*[A-Za-z]'; }
# A name that ends in TOKEN, SECRET, PASSWORD or _KEY, maybe with more
# parts such as _ENV or with a number, then = or :, maybe a quote, then the value.
# _KEYWORD is no such name. A value that starts with / is a path.
credential="$credential|(TOKEN|SECRET|PASSWORD|_KEY)(_?[0-9]+|_[A-Z0-9]+)*[[:space:]]*[:=][[:space:]]*[\"']?[A-Za-z0-9+_-][A-Za-z0-9+/_.-]{11,}"
# The same in any case, as JSON and YAML write it: a name that ends in
# token, secret, password or _key, then = or :, then a quoted value, or a
# bare one that ends the line or a word. A bare value with a dot or a
# bracket is code, such as token = base64.b64encode(raw).
named="(^|[^a-z0-9])[\"']?[a-z0-9_]*(token|secret|password|passwd|passwort|kennwort|_key)[\"']?"
named="$named[[:space:]]*[:=][[:space:]]*"
named="$named([\"'][A-Za-z0-9+_-][A-Za-z0-9+/_.-]{11,}|[A-Za-z0-9+_-][A-Za-z0-9+/_-]{11,}([[:space:]]|\$))"
# A shorter value, or one with other characters such as a password holds:
# in quotes, given to more names, also behind the type of a variable or
# an index, a bare one behind an environment variable or an option of a
# command, and one YAML ends a line with, maybe before a comment. mixed
# holds each to a digit and a letter, which a word of the code seldom has
# both of. A quoted value that begins with a $ is a reference, and one
# that holds it further on is not.
value="[^[:space:]\"'\\{}\$<>][^[:space:]\"'\\{}<>]{7,}"
bare="[^][[:space:]\"'\\{}\$<>(),;\`]{8,}"
names='(token|secret|password|passwd|passphrase|passwort|kennwort|pwd|api-?key|[_-]key|_pass)'
wide_named="$names[\"']?\\]?([[:space:]]*:[[:space:]]*[a-z][][a-z0-9_.| ]*)?"
wide_named="$wide_named[[:space:]]*[:=][[:space:]]*[\"']$value[\"']"
wide_named="$wide_named|--[a-z-]*(token|secret|password|passphrase|passwort|kennwort|api-?key)[ =][\"']?$bare"
wide_named="$wide_named|$names:[[:space:]]+$bare[[:space:]]*([[:space:]]#.*)?\$"
wide_env='(TOKEN|SECRET|PASSWORD|PASSWD|PASSPHRASE|PWD|_KEY|_PASS)'
wide_env="$wide_env(_?[0-9]+|_[A-Z0-9]+)*([\"'][[:space:]]*,[[:space:]]*[\"']$value[\"']|=$bare([[:space:]]|\$))"
# The value in quotes is what is between the last two, else what follows
# the name and its = or blank.
mixed() {
    awk '{
        sub(/[[:space:]]+#.*$/, "")
        sub(/[[:space:]]+$/, "")
        v = $0
        if (v ~ /["\047]$/) {
            v = substr(v, 1, length(v) - 1)
            sub(/^.*["\047]/, "", v)
        } else sub(/^[^=[:space:]]*[=[:space:]]+/, "", v)
        if (v ~ /[0-9]/ && v ~ /[A-Za-z]/) print
    }'
}
# What such a name is given in code without being a value: the path of
# a *_FILE setting, a constant or the name of an environment variable
# (SECRET_PREFIX), the name of a field in quotes ("refresh_token"), a
# type (IdempotencyKey), an attribute (tokens.refresh_token) and the
# folder a shell works in.
reference="_FILE[\"']?[[:space:]]*[:=]"
reference="$reference|^PWD=/"
reference="$reference|[:=][[:space:]]*[\"']?[A-Z][A-Z0-9]*(_[A-Z0-9]+)+\$"
reference="$reference|[:=][[:space:]]*[\"'][a-z]+(_[a-z]+)+\$"
reference="$reference|[:=][[:space:]]*[A-Z][a-z]+([A-Z][a-z]+)+\$"
reference="$reference|[:=][[:space:]]*[a-z_]+(\\.[a-z_]+)+\$"

# A key that names something and opens nothing: that of a send, of a
# cache, of an order, of a row. It is read without the word.
of_nothing='idempotency|Idempotency|IDEMPOTENCY|cache|Cache|CACHE|sort|Sort|SORT'
of_nothing="($of_nothing|primary|Primary|PRIMARY|foreign|Foreign|FOREIGN)"

# 3. Addresses on a domain of someone, as a person's or a supplier's
# would be.
#
# Something before the @, so a decorator is no address, and * for a
# sender pattern. A domain may hold letters beyond ASCII, and its last
# label is letters alone, so actions/checkout@v7.0.1 is no address. A
# label ends at & and #, so an escaped &gt; is not part of it.
label='[^][[:space:]@<>(){}"'"'"'`,;:/\\!?=|.&#]'
last='[^][[:space:][:digit:]@<>(){}"'"'"'`,;:/\\!?=|._*+%&#-]'
address="[A-Za-z0-9._%+*-]+@($label+\\.)+$last$last+"

# 4. A path of a machine or of a user. Something before a path is no
# part of a name, so a folder of the project passes.
start='(^|[^A-Za-z0-9_.])'
place='[A-Za-z]:[\\/]+Users[\\/]'
place="$place|$start/(Users|home)/[A-Za-z0-9_]|$start/mnt/[a-z]/|$start/root/[A-Za-z0-9_.]"
place="$place|\\\\wsl(\\.localhost|\\\$)\\\\"
place="$place|$start/[A-Za-z]/(Users|home|projects)/[A-Za-z0-9_]"
# A shared folder on another machine.
place="$place|"'\\\\[A-Za-z0-9._-]{2,}\\[A-Za-z0-9._$-]+'
# Any drive but the folders of programs, which a script may name.
drive='(^|[^A-Za-z0-9_.\\])[A-Za-z]:[\\/]+[A-Za-z0-9_]+( Files)?'

# 5. A character nobody sees, by its bytes in UTF-8: the soft hyphen, the
# marks of direction, the zero-width characters, the separators of lines
# and paragraphs, the word joiner and its kin, the byte order mark. A
# source writes its escape. A line that must hold one ends with
# "pragma: allowlist unseen".
unseen=$(printf '\302\255|\330\234|\342\200[\213-\217\250-\256]|\342\201[\240-\251]|\357\273\277')

# Say so and stop when a program or an expression does not work here, such
# as a grep without -o. Each expression has to find its part of a line
# that is made up, which is put together so that the hooks pass it.
finds() {
    if [ -z "$(printf '%s\n' "$3" | grep "$1" "$2" | "${4-cat}")" ]; then
        printf '%s: the checks do not work here, nothing was read.\n' "$hook" >&2
        exit 1
    fi
}
made_up='Ab1Ab1Ab1Ab1Ab1Ab1'
finds -aoE "$credential" "ghp_""$made_up"
finds -aoiE "$header" "TOKEN ""$made_up" with_digit
finds -aoE "$address_with_token" "https:/""/$made_up@git.example" with_both
finds -aoiE "$named" "password: ""$made_up"
finds -aoiE "$wide_named" "password: ""'$made_up'" mixed
finds -aoE "$wide_env" "PASSWORD1=""$made_up" mixed
finds -avE "$reference" "$made_up"
finds -aoE "$address" "ann@""mail.example"
finds -aoE "$place" "/home""/ann"
finds -aoE "$drive" "D:""/work"
(LC_ALL=C && export LC_ALL && finds -aoE "$unseen" "$(printf '\342\200\213')") || exit 1

# check_lines <lines> <what they are, for the notes>. It sets added,
# keyless, hits and found.
check_lines() {
    added=$(printf '%s\n' "$1" | grep -av 'pragma: allowlist secret' || true)
    keyless=$(printf '%s\n' "$added" | sed -E "s/$of_nothing[_-]([Kk]ey|KEY)/\\1/g")
    hits=$(
        {
            printf '%s\n' "$keyless" | grep -aoE "$credential" || true
            printf '%s\n' "$keyless" | grep -aoiE "$header" | with_digit || true
            printf '%s\n' "$keyless" | grep -aoE "$address_with_token" | with_both || true
            printf '%s\n' "$keyless" | grep -aoiE "$named" || true
            printf '%s\n' "$keyless" | grep -aoiE "$wide_named" | mixed || true
            printf '%s\n' "$keyless" | grep -aoE "$wide_env" | mixed || true
        } \
            | sed 's/^[[:space:]]*//; s/[[:space:]]*$//' \
            | grep -avE "$reference" \
            | awk '!seen[$0]++' \
            || true
    )
    if [ -n "$hits" ]; then
        # Only the start of each: the terminal is no place for the rest.
        note "$2 look like a credential, each begins with:"
        # What is no character of ASCII stays out, such as the mark of UTF-16.
        printf '%s\n' "$hits" | LC_ALL=C tr -cd '\n\040-\176' | cut -c 1-12 \
            | sed 's/^/  /' >&2
    fi

    # What passes: a domain reserved for examples and tests (RFC 2606, RFC
    # 6761) with its subdomains, a placeholder such as *@*.de, the address
    # of a commit trailer and GitHub's private commit addresses.
    found=$(
        printf '%s\n' "$added" | grep -aoE "$address" | awk '
            {
                a = tolower($0)
                d = substr(a, index(a, "@") + 1)
                if (a == "noreply@anthropic.com") next
                if (d == "users.noreply.github.com") next
                if (d ~ /\.(example|test|invalid|localhost)$/) next
                if (d ~ /(^|\.)example\.(com|org|net)$/) next
                n = split(d, parts, ".")
                k = 0
                for (i = 1; i <= n; i++) if (parts[i] != "*") k++
                if (k < 2) next
                if (!seen[$0]++) print
            }' || true
    )
    if [ -n "$found" ]; then
        note "$2 name an address on a domain that is not reserved for examples:"
        printf '%s\n' "$found" | sed 's/^/  /' >&2
    fi

    found=$(
        {
            printf '%s\n' "$added" | grep -aoE "$place" || true
            printf '%s\n' "$added" | grep -aoE "$drive" \
                | grep -avE '[\\/](Program Files|Windows)$' || true
        } | sort -u
    )
    if [ -n "$found" ]; then
        note "$2 name a path of a machine:"
        printf '%s\n' "$found" | sed 's/^/  /' >&2
    fi

    if printf '%s\n' "$1" | grep -av 'pragma: allowlist unseen' \
        | LC_ALL=C grep -aqE "$unseen"; then
        note "$2 hold a character nobody sees: write it as its escape"
    fi
}

# The added lines of a diff without the + of it, so a line that begins
# with @, such as a decorator, stays what it is. The headers of a file,
# from diff --git to the first @@, are left out, and an added line whose
# text begins with ++ b/ is no header.
#
# Every file is read as text, whatever git takes it for, but the kinds
# that are none. A NUL is dropped: Windows PowerShell writes UTF-16,
# which is a NUL beside each letter.
#
# The diff lies in a file for a moment, since a pipe does not say that git
# failed.
#
# added_by <a command of git that prints a diff, with its arguments>
added_by() {
    diff=$(mktemp) || exit 1
    trap 'rm -f "$diff"' EXIT
    git "$@" --text --no-color --no-ext-diff --no-textconv -U0 -- . \
        ':(exclude,icase)*.png' ':(exclude,icase)*.jpg' ':(exclude,icase)*.jpeg' \
        ':(exclude,icase)*.gif' ':(exclude,icase)*.webp' ':(exclude,icase)*.ico' \
        ':(exclude,icase)*.woff' ':(exclude,icase)*.woff2' ':(exclude,icase)*.pdf' > "$diff" || exit 1
    tr -d '\000' < "$diff" \
        | awk '/^diff --git /{h=1;next} /^@@/{h=0;next} !h && /^\+/{print substr($0,2)}'
}

# stop_when_refused <what did not happen>
stop_when_refused() {
    if [ "$fail" -ne 0 ]; then
        printf '%s: %s (override with --no-verify).\n' "$hook" "$1" >&2
        exit 1
    fi
}
