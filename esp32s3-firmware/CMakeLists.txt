# The following lines of boilerplate have to be in your project's
# CMakeLists in this exact order for cmake to work correctly
cmake_minimum_required(VERSION 3.22)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
# "Trim" the build. Include the minimal set of components, main, and anything it depends on.
idf_build_set_property(MINIMAL_BUILD ON)
option(INITIAL_ENROLLMENT "Build the USB-only initial embedding capture app" OFF)
# ESP-IDF discovers component dependencies in a separate CMake process.
idf_build_set_property(INITIAL_ENROLLMENT "${INITIAL_ENROLLMENT}")
project(face_embedding)
