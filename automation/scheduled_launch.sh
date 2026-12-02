#!/bin/bash
# Installed beside the Applet, outside Desktop, so launchd can read it without TCC.
# The schedule follows the Mac's local clock; paper dates may still use RAVEN_TZ.
raven_schedule_allows() {
    case "${1:-}" in
        [1-5][0-2][0-9][0-5][0-9]) ;;
        *) return 1 ;;
    esac
    local time_of_day=$((10#${1:1:4}))
    [ "$time_of_day" -ge 1030 ] && [ "$time_of_day" -le 1300 ]
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    # Ignore an inherited TZ: launchd calendar events use the system time zone.
    now="$(env -u TZ date +%u%H%M)" || exit 1
    if ! raven_schedule_allows "$now"; then
        echo "RAVEN：不在工作日 10:30–13:00 本地时间窗口内，跳过自动抓取。"
        exit 0
    fi
    if [ "$#" -ne 1 ] || [ ! -d "$1" ]; then
        echo "ERROR: 缺少 RAVENAutomation.app 路径" >&2
        exit 1
    fi
    exec /usr/bin/open -g -n -a "$1"
fi
