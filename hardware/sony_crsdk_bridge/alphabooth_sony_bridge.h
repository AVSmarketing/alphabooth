#pragma once

#include <stdint.h>

#ifdef _WIN32
  #ifdef ALPHABOOTH_BRIDGE_EXPORTS
    #define AB_API __declspec(dllexport)
  #else
    #define AB_API __declspec(dllimport)
  #endif
#else
  #define AB_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

/**
 * Initialize Sony Camera Remote SDK (CrSDK).
 * Returns 0 on success, non-zero error code on failure.
 */
AB_API int ab_init(void);

/**
 * Enumerate USB-C cameras and connect to the first Sony A7M4 / A7M5 in PC Remote mode.
 * Returns 0 on success, non-zero if no camera found or connection failed.
 */
AB_API int ab_connect_usb(void);

/**
 * Query connection state and camera model name.
 * Returns 1 if connected, 0 if disconnected.
 */
AB_API int ab_get_status(char* out_model_buf, int buf_len);

/**
 * Copy the latest LiveView JPEG frame into caller-owned buffer.
 * Returns 0 on success, non-zero if frame unavailable or buffer too small.
 */
AB_API int ab_get_liveview_jpeg(uint8_t* out_buf, int max_len, int* out_written);

/**
 * Trigger shutter release and save the captured full-resolution JPEG to utf8_path.
 * Returns 0 on success, non-zero on error.
 */
AB_API int ab_capture_to_file(const char* utf8_path);

/**
 * Disconnect camera and release Sony CrSDK resources.
 */
AB_API void ab_release(void);

#ifdef __cplusplus
}
#endif
