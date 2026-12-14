cmake_minimum_required(VERSION 3.22)
project(whobee_fpv C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(FPVDROID_DIR "$ENV{HOME}/Projects/ext/fpvDROID" CACHE PATH "fpvDROID source")
set(FPVDROID_RADIO ON CACHE BOOL "" FORCE)
add_subdirectory(${FPVDROID_DIR}/native fpvdroid EXCLUDE_FROM_ALL)
find_package(Threads REQUIRED)

# the real receiver: the TP-Link T4U v3 (or any RTL8812BU) on USB
add_executable(whobee_rx whobee_rx.cpp)
target_link_libraries(whobee_rx PRIVATE fpvdroid_radio Threads::Threads)
target_compile_options(whobee_rx PRIVATE -O2 -Wall)

# demo mode: the same bridge with fpvDROID's simulated adapter playing a recording (KP_SIM_FILE)
set(R ${FPVDROID_DIR}/native/radio)
add_executable(whobee_sim whobee_rx.cpp
  ${R}/radio.cpp ${R}/radio_hdz.cpp ${R}/radio_status.cpp ${R}/radio_watch.cpp ${R}/analog_gain.cpp
  ${R}/blind_spot_repair.cpp ${R}/combine.cpp ${R}/fallback_policy.cpp ${R}/frame_gate.cpp ${R}/gain_control.cpp
  ${R}/hdz_scan.cpp ${R}/hdz_watch.cpp ${R}/osd_draw.cpp ${R}/pilots.cpp ${R}/recording.cpp ${R}/scan.cpp
  ${R}/steps.cpp ${R}/sweep.cpp ${R}/thread_placement.cpp ${FPVDROID_DIR}/native/tools/sim_receiver.cpp)
target_include_directories(whobee_sim PRIVATE ${R})
target_link_libraries(whobee_sim PRIVATE fpvdroid_dsp hdz_dsp wsdrcore Threads::Threads)
target_compile_options(whobee_sim PRIVATE -O2 -Wall)
