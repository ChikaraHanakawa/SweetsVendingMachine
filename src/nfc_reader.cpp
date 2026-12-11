#include <libusb-1.0/libusb.h>
#include <cstdint>
#include <vector>
#include <string>
#include <iostream>
#include <iomanip>
#include <stdexcept>
#include <chrono>
#include <thread>

void main() {
    libusb_context* ctx = nullptr;
    int r = libusb_init(&ctx);
    if (r != 0) {
        std::cerr << "init失敗" << libusb_error_name(r) << std::endl;
    }

    struct libusb_device_descriptor desc;
    libusb_device_handle *handle;

    for (i = 0; i < cnt; i++) {
        libusb_device *dev = list[i];
        libusb_get_device_descriptor(device, &desc);
        libusb_open(devive, &handle)
    }

    libusb_exit(ctx);
    return 0;
}
