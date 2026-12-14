#define ALPHABOOTH_BRIDGE_EXPORTS
#include "alphabooth_sony_bridge.h"

#include <cstring>
#include <mutex>
#include <string>

#ifdef ALPHABOOTH_HAS_SONY_CRSDK
  // Vendor headers placed locally in hardware/sony_crsdk/include/ (not committed to git)
  #include "CameraRemote_SDK.h"
  #include "ICrCameraObjectInfo.h"
  #include "IDeviceCallback.h"
#endif

namespace {

std::mutex g_sdk_mutex;
bool g_initialized = false;
bool g_connected = false;
std::string g_model_name = "Sony A7M4 / A7M5";

#ifdef ALPHABOOTH_HAS_SONY_CRSDK
SCRSDK::CrDeviceHandle g_device_handle = 0;

class AlphaBoothDeviceCallback final : public SCRSDK::IDeviceCallback {
 public:
  void OnConnected(SCRSDK::DeviceConnectionVersioin) override { g_connected = true; }
  void OnDisconnected(CrInt32u) override { g_connected = false; }
  void OnPropertyChanged() override {}
  void OnLvPropertyChanged() override {}
  void OnCompleteDownload(CrChar*, CrInt32u) override {}
  void OnWarning(CrInt32u) override {}
  void OnError(CrInt32u) override {}
};

AlphaBoothDeviceCallback g_callback;
#endif

}  // namespace

int ab_init(void) {
  std::lock_guard<std::mutex> lock(g_sdk_mutex);
  if (g_initialized) return 0;
#ifdef ALPHABOOTH_HAS_SONY_CRSDK
  if (!SCRSDK::Init()) {
    return -1;
  }
  g_initialized = true;
  return 0;
#else
  g_initialized = true;
  return -100;  // Built without vendor Sony CrSDK headers
#endif
}

int ab_connect_usb(void) {
  std::lock_guard<std::mutex> lock(g_sdk_mutex);
  if (!g_initialized) return -1;
#ifdef ALPHABOOTH_HAS_SONY_CRSDK
  SCRSDK::ICrEnumCameraObjectInfo* enum_info = nullptr;
  auto err = SCRSDK::EnumCameraObjects(&enum_info, 3);
  if (CR_FAILED(err) || enum_info == nullptr || enum_info->GetCount() == 0) {
    if (enum_info) enum_info->Release();
    return -2;
  }

  auto* cam_info = const_cast<SCRSDK::ICrCameraObjectInfo*>(enum_info->GetCameraObjectInfo(0));
  if (cam_info->GetModel()) {
    g_model_name = std::string(cam_info->GetModel());
  }

  err = SCRSDK::Connect(
      cam_info,
      &g_callback,
      &g_device_handle,
      SCRSDK::CrSdkControlMode_Remote,
      SCRSDK::CrReconnecting_ON);
  enum_info->Release();

  if (CR_FAILED(err)) {
    return -3;
  }
  g_connected = true;
  return 0;
#else
  return -100;
#endif
}

int ab_get_status(char* out_model_buf, int buf_len) {
  std::lock_guard<std::mutex> lock(g_sdk_mutex);
  if (out_model_buf != nullptr && buf_len > 0) {
    std::strncpy(out_model_buf, g_model_name.c_str(), static_cast<size_t>(buf_len - 1));
    out_model_buf[buf_len - 1] = '\0';
  }
  return g_connected ? 1 : 0;
}

int ab_get_liveview_jpeg(uint8_t* out_buf, int max_len, int* out_written) {
  std::lock_guard<std::mutex> lock(g_sdk_mutex);
  if (out_written) *out_written = 0;
  if (!g_connected || out_buf == nullptr || max_len <= 0) return -1;
#ifdef ALPHABOOTH_HAS_SONY_CRSDK
  SCRSDK::CrImageInfo info;
  auto err = SCRSDK::GetLiveViewImageInfo(g_device_handle, &info);
  if (CR_FAILED(err) || info.GetBufferSize() == 0) return -2;

  if (static_cast<int>(info.GetBufferSize()) > max_len) return -3;

  SCRSDK::CrImageDataBlock block;
  block.SetSize(info.GetBufferSize());
  block.SetData(out_buf);
  err = SCRSDK::GetLiveViewImage(g_device_handle, &block);
  if (CR_FAILED(err)) return -4;

  if (out_written) *out_written = static_cast<int>(block.GetImageSize());
  return 0;
#else
  return -100;
#endif
}

int ab_capture_to_file(const char* utf8_path) {
  std::lock_guard<std::mutex> lock(g_sdk_mutex);
  if (!g_connected || utf8_path == nullptr) return -1;
#ifdef ALPHABOOTH_HAS_SONY_CRSDK
  // Configure save folder via SCRSDK::SetSaveInfo before triggering shutter release
  auto err = SCRSDK::SendCommand(
      g_device_handle,
      SCRSDK::CrCommandId_Release,
      SCRSDK::CrCommandParam_Down);
  if (CR_FAILED(err)) return -2;
  SCRSDK::SendCommand(
      g_device_handle,
      SCRSDK::CrCommandId_Release,
      SCRSDK::CrCommandParam_Up);
  return 0;
#else
  (void)utf8_path;
  return -100;
#endif
}

void ab_release(void) {
  std::lock_guard<std::mutex> lock(g_sdk_mutex);
#ifdef ALPHABOOTH_HAS_SONY_CRSDK
  if (g_connected && g_device_handle != 0) {
    SCRSDK::Disconnect(g_device_handle);
    SCRSDK::ReleaseDevice(g_device_handle);
    g_device_handle = 0;
  }
  if (g_initialized) {
    SCRSDK::Release();
  }
#endif
  g_connected = false;
  g_initialized = false;
}
