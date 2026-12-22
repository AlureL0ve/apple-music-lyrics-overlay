// Native replacement for smtc_reader.ps1.
// Reads the Windows "now playing" session (SMTC) and prints one JSON line per poll,
// in the same format as the PowerShell reader. Read-only: it never controls playback.
// Usage: smtc_reader.exe [-IntervalMs 500] [-Once]
// Playback control (one-shot): smtc_reader.exe -Command prev|toggle|next
// Sends the command only to the Apple Music session, then exits.

#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Media.Control.h>

#include <windows.h>
#include <fcntl.h>
#include <io.h>

#include <chrono>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

using namespace winrt;
using namespace winrt::Windows::Media::Control;

namespace {

std::string utf8(winrt::hstring const& s) {
    if (s.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), nullptr, 0, nullptr, nullptr);
    std::string out(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), out.data(), n, nullptr, nullptr);
    return out;
}

// Same escaping as PowerShell's ConvertTo-Json: quotes, backslashes, control
// characters, and non-ASCII characters as \uXXXX.
void append_json_string(std::string& out, std::string const& s) {
    out += '"';
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) {
            switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof buf, "\\u%04x", c);
                    out += buf;
                } else {
                    out += static_cast<char>(c);
                }
            }
            ++i;
            continue;
        }
        // Decode one UTF-8 sequence into a code point.
        uint32_t cp = 0;
        int len = 1;
        if ((c & 0xE0) == 0xC0) { cp = c & 0x1F; len = 2; }
        else if ((c & 0xF0) == 0xE0) { cp = c & 0x0F; len = 3; }
        else if ((c & 0xF8) == 0xF0) { cp = c & 0x07; len = 4; }
        else { cp = 0xFFFD; }
        for (int k = 1; k < len; ++k) {
            if (i + k >= s.size()) { cp = 0xFFFD; len = k; break; }
            cp = (cp << 6) | (static_cast<unsigned char>(s[i + k]) & 0x3F);
        }
        i += static_cast<size_t>(len);
        char buf[16];
        if (cp >= 0x10000) {
            cp -= 0x10000;
            std::snprintf(buf, sizeof buf, "\\u%04x\\u%04x", 0xD800 + (cp >> 10), 0xDC00 + (cp & 0x3FF));
        } else {
            std::snprintf(buf, sizeof buf, "\\u%04x", cp);
        }
        out += buf;
    }
    out += '"';
}

std::string number(double v, int digits) {
    char buf[64];
    if (digits == 3) std::snprintf(buf, sizeof buf, "%.3f", v);
    else std::snprintf(buf, sizeof buf, "%.15g", v);
    return buf;
}

void emit_line(std::string const& line) {
    std::fwrite(line.data(), 1, line.size(), stdout);
    std::fputc('\n', stdout);
    std::fflush(stdout);
}

const char* status_name(GlobalSystemMediaTransportControlsSessionPlaybackStatus s) {
    switch (s) {
    case GlobalSystemMediaTransportControlsSessionPlaybackStatus::Closed: return "Closed";
    case GlobalSystemMediaTransportControlsSessionPlaybackStatus::Opened: return "Opened";
    case GlobalSystemMediaTransportControlsSessionPlaybackStatus::Changing: return "Changing";
    case GlobalSystemMediaTransportControlsSessionPlaybackStatus::Stopped: return "Stopped";
    case GlobalSystemMediaTransportControlsSessionPlaybackStatus::Playing: return "Playing";
    case GlobalSystemMediaTransportControlsSessionPlaybackStatus::Paused: return "Paused";
    }
    return "";
}

double unix_seconds(winrt::Windows::Foundation::DateTime dt) {
    // DateTime counts 100 ns ticks since 1601-01-01 UTC.
    auto ticks = dt.time_since_epoch().count();
    return static_cast<double>(ticks - 116444736000000000LL) / 1e7;
}

double span_seconds(winrt::Windows::Foundation::TimeSpan ts) {
    return static_cast<double>(ts.count()) / 1e7;
}

double round3(double v) { return std::round(v * 1000.0) / 1000.0; }

bool like_apple_music_win(std::wstring id) {
    for (auto& ch : id) ch = static_cast<wchar_t>(towlower(ch));
    return id.find(L"appleinc.applemusicwin") != std::wstring::npos;
}

bool like_apple_music(std::wstring id) {
    for (auto& ch : id) ch = static_cast<wchar_t>(towlower(ch));
    return id.find(L"applemusic") != std::wstring::npos;
}

std::string field(const char* name, std::string const& value, bool comma = true) {
    std::string out = "\"";
    out += name;
    out += "\":";
    append_json_string(out, value);
    if (comma) out += ",";
    return out;
}

std::string raw_field(const char* name, std::string const& value, bool comma = true) {
    std::string out = "\"";
    out += name;
    out += "\":";
    out += value;
    if (comma) out += ",";
    return out;
}

// Commands (prev / toggle / next) written as lines to stdin by the overlay.
// Handled by the already running reader, so no new process is started per click.
std::mutex g_cmd_mutex;
std::vector<std::wstring> g_cmds;
bool g_stdin_closed = false;

void stdin_thread() {
    std::string line;
    while (std::getline(std::cin, line)) {
        while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
        std::wstring cmd(line.begin(), line.end());
        for (auto& ch : cmd) ch = static_cast<wchar_t>(towlower(ch));
        if (cmd == L"prev" || cmd == L"next" || cmd == L"toggle") {
            std::lock_guard<std::mutex> lock(g_cmd_mutex);
            g_cmds.push_back(cmd);
        }
    }
    std::lock_guard<std::mutex> lock(g_cmd_mutex);
    g_stdin_closed = true;
}

std::vector<std::wstring> take_commands() {
    std::lock_guard<std::mutex> lock(g_cmd_mutex);
    std::vector<std::wstring> out;
    out.swap(g_cmds);
    return out;
}

// Send one command to the Apple Music session only. Returns false if there is none.
bool send_to_apple_music(GlobalSystemMediaTransportControlsSessionManager const& manager, std::wstring const& cmd) {
    GlobalSystemMediaTransportControlsSession session{ nullptr };
    auto sessions = manager.GetSessions();
    for (auto const& s : sessions) {
        if (like_apple_music_win(std::wstring(s.SourceAppUserModelId()))) { session = s; break; }
    }
    if (!session) {
        for (auto const& s : sessions) {
            if (like_apple_music(std::wstring(s.SourceAppUserModelId()))) { session = s; break; }
        }
    }
    if (!session) return false;
    if (cmd == L"prev") session.TrySkipPreviousAsync().get();
    else if (cmd == L"next") session.TrySkipNextAsync().get();
    else if (cmd == L"toggle") session.TryTogglePlayPauseAsync().get();
    return true;
}

}  // namespace

int run_command(std::wstring cmd) {
    for (auto& ch : cmd) ch = static_cast<wchar_t>(towlower(ch));
    try {
        auto manager = GlobalSystemMediaTransportControlsSessionManager::RequestAsync().get();
        GlobalSystemMediaTransportControlsSession session{ nullptr };
        auto sessions = manager.GetSessions();
        for (auto const& s : sessions) {
            if (like_apple_music_win(std::wstring(s.SourceAppUserModelId()))) { session = s; break; }
        }
        if (!session) {
            for (auto const& s : sessions) {
                if (like_apple_music(std::wstring(s.SourceAppUserModelId()))) { session = s; break; }
            }
        }
        // No fallback to another app's session: controls only ever reach Apple Music.
        if (!session) {
            emit_line("{\"ok\":true,\"session\":false,\"sent\":false}");
            return 0;
        }
        bool sent = false;
        if (cmd == L"prev") sent = session.TrySkipPreviousAsync().get();
        else if (cmd == L"next") sent = session.TrySkipNextAsync().get();
        else if (cmd == L"toggle") sent = session.TryTogglePlayPauseAsync().get();
        else {
            emit_line("{\"ok\":false,\"error\":\"unknown command\"}");
            return 2;
        }
        std::string out = "{";
        out += raw_field("ok", "true");
        out += raw_field("session", "true");
        out += raw_field("sent", sent ? "true" : "false");
        out += field("app", utf8(session.SourceAppUserModelId()), false);
        out += "}";
        emit_line(out);
        return 0;
    } catch (winrt::hresult_error const& e) {
        std::string out = "{";
        out += raw_field("ok", "false");
        out += field("error", utf8(e.message()), false);
        out += "}";
        emit_line(out);
        return 1;
    } catch (...) {
        emit_line("{\"ok\":false,\"error\":\"unknown error\"}");
        return 1;
    }
}

int wmain(int argc, wchar_t** argv) {
    int interval = 500;
    bool once = false;
    std::wstring command;
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i];
        std::wstring low = a;
        for (auto& ch : low) ch = static_cast<wchar_t>(towlower(ch));
        if (low == L"-intervalms" && i + 1 < argc) interval = _wtoi(argv[++i]);
        else if (low == L"-once") once = true;
        else if (low == L"-command" && i + 1 < argc) command = argv[++i];
    }
    if (!command.empty()) {
        _setmode(_fileno(stdout), _O_BINARY);
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
        return run_command(command);
    }
    _setmode(_fileno(stdout), _O_BINARY);

    winrt::init_apartment(winrt::apartment_type::multi_threaded);

    if (!once) {
        std::thread(stdin_thread).detach();
    }

    GlobalSystemMediaTransportControlsSessionManager manager{ nullptr };
    auto fast_until = std::chrono::steady_clock::now();

    for (;;) {
        // Handle pending commands first, then report the new state right away.
        auto cmds = take_commands();
        bool did_command = false;
        for (auto const& cmd : cmds) {
            try {
                if (!manager) manager = GlobalSystemMediaTransportControlsSessionManager::RequestAsync().get();
                send_to_apple_music(manager, cmd);
                did_command = true;
            } catch (...) {
                manager = nullptr;
            }
        }
        if (did_command) {
            // Apple Music updates its state shortly after the command; poll quickly for a moment.
            std::this_thread::sleep_for(std::chrono::milliseconds(30));
            fast_until = std::chrono::steady_clock::now() + std::chrono::milliseconds(1500);
        }

        try {
            if (!manager) {
                manager = GlobalSystemMediaTransportControlsSessionManager::RequestAsync().get();
            }
            GlobalSystemMediaTransportControlsSession session{ nullptr };
            auto sessions = manager.GetSessions();
            for (auto const& s : sessions) {
                if (like_apple_music_win(std::wstring(s.SourceAppUserModelId()))) { session = s; break; }
            }
            if (!session) {
                for (auto const& s : sessions) {
                    if (like_apple_music(std::wstring(s.SourceAppUserModelId()))) { session = s; break; }
                }
            }
            if (!session) session = manager.GetCurrentSession();

            if (!session) {
                emit_line("{\"ok\":true,\"session\":false}");
            } else {
                auto props = session.TryGetMediaPropertiesAsync().get();
                auto pb = session.GetPlaybackInfo();
                auto tl = session.GetTimelineProperties();
                double rate = 1.0;
                if (auto r = pb.PlaybackRate()) rate = r.Value();
                auto now = winrt::clock::now();

                std::string out = "{";
                out += field("artist", utf8(props.Artist()));
                out += field("album", utf8(props.AlbumTitle()));
                out += raw_field("position", number(round3(span_seconds(tl.Position())), 3));
                out += field("app", utf8(session.SourceAppUserModelId()));
                out += raw_field("updated", number(round3(unix_seconds(tl.LastUpdatedTime())), 3));
                out += raw_field("rate", number(rate, 0));
                out += raw_field("ok", "true");
                out += field("status", status_name(pb.PlaybackStatus()));
                out += raw_field("session", "true");
                out += field("title", utf8(props.Title()));
                out += raw_field("duration", number(round3(span_seconds(tl.EndTime())), 3));
                out += raw_field("now", number(round3(unix_seconds(now)), 3), false);
                out += "}";
                emit_line(out);
            }
        } catch (winrt::hresult_error const& e) {
            manager = nullptr;
            std::string out = "{";
            out += raw_field("ok", "false");
            out += field("error", utf8(e.message()), false);
            out += "}";
            emit_line(out);
        } catch (...) {
            manager = nullptr;
            emit_line("{\"ok\":false,\"error\":\"unknown error\"}");
        }
        if (once) break;
        int slice = 15;
        int waited = 0;
        int target = interval;
        if (std::chrono::steady_clock::now() < fast_until) target = 50;
        while (waited < target) {
            {
                std::lock_guard<std::mutex> lock(g_cmd_mutex);
                if (!g_cmds.empty()) break;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(slice));
            waited += slice;
        }
    }
    return 0;
}
