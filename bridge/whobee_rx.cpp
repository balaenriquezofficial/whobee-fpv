// Whobee FPV bridge: keeps fpvDROID's radio open and lets the app drive it.
// SPDX-License-Identifier: GPL-2.0-only
//   stdin  (one command per line): scan [MHZ [hdz]] | watch MHZ [hdz] | sweep LO HI | idle | record SECS PREFIX
//                                  | gain auto | gain DB | quit
//   stdout: pictures, newest only: "WBF1" + uint32 width + uint32 height + uint32 0, then width*height*4 bytes (RGBx)
//   stderr: "S {status json}" twice a second, "P {spectrum json}" while sweeping or scanning,
//           "E message" when the adapter can't be opened, plus the radio's own log lines.
// Made by Whobeefpv & Claude. Uses fpvDROID's radio (GPL-2.0).
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <iostream>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include "radio.h"

using namespace kp;
using clk = std::chrono::steady_clock;

static std::atomic<bool> g_stop{false};

// ---- newest picture only: the decoder never waits for the app ----
static std::mutex g_fm;
static std::condition_variable g_fcv;
static std::vector<uint8_t> g_frame;
static int g_fw = 0, g_fh = 0;
static bool g_fnew = false;

static void writer_loop() {
  std::vector<uint8_t> buf;
  int w = 0, h = 0;
  while (!g_stop) {
    {
      std::unique_lock<std::mutex> lk(g_fm);
      g_fcv.wait_for(lk, std::chrono::milliseconds(200), [] { return g_fnew || g_stop.load(); });
      if (!g_fnew) continue;
      buf.swap(g_frame);
      w = g_fw; h = g_fh;
      g_fnew = false;
    }
    const uint32_t hdr[4] = {0x31464257u /* "WBF1" */, static_cast<uint32_t>(w), static_cast<uint32_t>(h), 0};
    if (std::fwrite(hdr, sizeof hdr, 1, stdout) != 1 ||
        std::fwrite(buf.data(), 1, static_cast<size_t>(w) * h * 4, stdout) != static_cast<size_t>(w) * h * 4 ||
        std::fflush(stdout) != 0) {
      g_stop = true;  // the app went away
    }
  }
}

// ---- commands from the app ----
static std::mutex g_cm;
static std::deque<std::string> g_cmds;

static void reader_loop() {
  std::string line;
  while (!g_stop && std::getline(std::cin, line)) {
    std::lock_guard<std::mutex> lk(g_cm);
    g_cmds.push_back(line);
  }
  g_stop = true;  // stdin closed: the app is gone
}

struct Wanted {               // what the app asked for, re-applied after the adapter is (re)opened
  std::string mode = "scan";  // scan | watch | sweep | idle
  double mhz = 0, lo = 5300, hi = 6000;
  Kind kind = Kind::Analog;
};

static void apply(Radio &radio, const Wanted &w) {
  if (w.mode == "watch") radio.watch(w.mhz * 1e6, w.kind);
  else if (w.mode == "sweep") radio.sweep(w.lo * 1e6, w.hi * 1e6);
  else if (w.mode == "idle") radio.idle();
  else radio.scan(w.mhz * 1e6, w.kind);
}

int main(int argc, char **argv) {
  Wanted want;
  for (int i = 1; i < argc; i++) {  // optional first command, e.g. --watch 5769 --hdz
    const std::string k = argv[i];
    if (k == "--watch" && i + 1 < argc) { want.mode = "watch"; want.mhz = std::atof(argv[++i]); }
    else if (k == "--hdz") want.kind = Kind::Hdz;
    else if (k == "--idle") want.mode = "idle";
  }
  std::signal(SIGINT, [](int) { g_stop = true; });
  std::signal(SIGTERM, [](int) { g_stop = true; });
  std::signal(SIGPIPE, SIG_IGN);

  Radio radio([](const Frame &f) {
    if (!f.finished()) return;
    std::lock_guard<std::mutex> lk(g_fm);
    const size_t n = static_cast<size_t>(f.width) * f.height * 4;
    g_frame.assign(f.data, f.data + n);
    g_fw = f.width; g_fh = f.height;
    g_fnew = true;
    g_fcv.notify_one();
  });
  PictureOpts pic;
  pic.strips = false;
  radio.set_picture(pic);

  std::thread writer(writer_loop);
  std::thread reader(reader_loop);
  reader.detach();  // blocked in getline until stdin closes

  bool open = false;
  auto next_open = clk::now(), next_status = clk::now();
  std::string last_err;
  while (!g_stop) {
    const auto now = clk::now();
    // (re)open the adapter: it can be plugged in after the app starts, or come loose mid-flight
    if (open && radio.dead()) {
      std::fprintf(stderr, "E adapter stopped, reopening\n");
      radio.close();
      open = false;
    }
    if (!open && now >= next_open) {
      try {
        radio.open(-1);
        open = true;
        last_err.clear();
        std::fprintf(stderr, "O opened%s\n", radio.superspeed() ? " usb3" : " usb2");
        apply(radio, want);
      } catch (const std::exception &e) {
        if (last_err != e.what()) std::fprintf(stderr, "E %s\n", e.what());
        last_err = e.what();
        next_open = now + std::chrono::seconds(3);
      }
    }
    // commands
    std::deque<std::string> cmds;
    {
      std::lock_guard<std::mutex> lk(g_cm);
      cmds.swap(g_cmds);
    }
    for (const std::string &c : cmds) {
      std::istringstream in(c);
      std::string op;
      in >> op;
      if (op == "quit") { g_stop = true; break; }
      if (op == "scan" || op == "watch") {
        Wanted w;
        w.mode = op;
        std::string k;
        if (!(in >> w.mhz)) {          // "scan" alone: no preference
          if (op == "watch") continue;
          w.mhz = 0;
        }
        in >> k;                         // optional "hdz"
        w.kind = (k == "hdz") ? Kind::Hdz : Kind::Analog;
        want = w;
        if (open) apply(radio, want);
      } else if (op == "sweep") {
        Wanted w;
        w.mode = "sweep";
        in >> w.lo >> w.hi;
        if (in.fail()) { w.lo = 5300; w.hi = 6000; }
        want = w;
        if (open) apply(radio, want);
      } else if (op == "idle") {
        want = Wanted{};
        want.mode = "idle";
        if (open) radio.idle();
      } else if (op == "record") {
        double secs = 0;
        std::string prefix;
        in >> secs >> prefix;
        if (open && secs > 0 && !prefix.empty()) radio.record(secs, prefix);
      } else if (op == "gain") {
        std::string v;
        in >> v;
        if (open) {
          if (v == "auto") radio.set_app_gain(true);
          else { radio.set_app_gain(false); radio.set_gain(std::atof(v.c_str())); }
        }
      }
    }
    // status for the app
    if (now >= next_status) {
      next_status = now + std::chrono::milliseconds(500);
      if (open) {
        std::fprintf(stderr, "S %s\n", radio.status_json().c_str());
        if (want.mode == "sweep" || want.mode == "scan")
          std::fprintf(stderr, "P %s\n", radio.spectrum_json(want.lo * 1e6, want.hi * 1e6).c_str());
      } else {
        std::fprintf(stderr, "S {\"open\":false,\"error\":\"%s\"}\n", last_err.c_str());
      }
      std::fflush(stderr);
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
  }
  g_stop = true;
  g_fcv.notify_all();
  writer.join();
  if (open) radio.close();
  return 0;
}
