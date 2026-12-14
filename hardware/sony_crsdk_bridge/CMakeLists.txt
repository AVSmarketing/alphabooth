cmake_minimum_required(VERSION 3.20)
project(alphabooth_sony_bridge LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Vendor Sony Camera Remote SDK root (placed locally, ignored by .gitignore)
set(SONY_CRSDK_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../sony_crsdk" CACHE PATH "Path to Sony CrSDK root")

add_library(alphabooth_sony_bridge SHARED
    alphabooth_sony_bridge.h
    alphabooth_sony_bridge.cpp
)

if(EXISTS "${SONY_CRSDK_ROOT}/include/CameraRemote_SDK.h")
    message(STATUS "Found Sony CrSDK headers at ${SONY_CRSDK_ROOT}/include")
    target_compile_definitions(alphabooth_sony_bridge PRIVATE ALPHABOOTH_HAS_SONY_CRSDK=1)
    target_include_directories(alphabooth_sony_bridge PRIVATE "${SONY_CRSDK_ROOT}/include")
    target_link_directories(alphabooth_sony_bridge PRIVATE "${SONY_CRSDK_ROOT}/lib")
    if(WIN32)
        target_link_libraries(alphabooth_sony_bridge PRIVATE Cr_Core)
    endif()
else()
    message(WARNING "Sony CrSDK headers not found at ${SONY_CRSDK_ROOT}/include. Building stub bridge.")
endif()

set_target_properties(alphabooth_sony_bridge PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${SONY_CRSDK_ROOT}/bin"
    LIBRARY_OUTPUT_DIRECTORY "${SONY_CRSDK_ROOT}/bin"
)
