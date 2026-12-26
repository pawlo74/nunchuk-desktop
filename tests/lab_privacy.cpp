#include "../app/LabPrivacy.h"
#include <cstdio>
int main() {
    using LabPrivacy::maySendDeviceId;
    const QString api = "https://api.nunchuk.io/v1.1/";
    for (auto p : {"app/electrum", "app/check-for-update", "fees/recommended", "user/me",
                   "user-wallets/configs/setup", "shared-wallets/devices/register", "x?u=/v1.1/passport/"})
        if (maySendDeviceId(QUrl(api + p), false)) { printf("FAIL guest %s\n", p); return 1; }
    for (auto p : {"passport/sign-in", "passport/pkey/signin", "user-wallets/signin-dummy/1"})
        if (!maySendDeviceId(QUrl(api + p), false)) { printf("FAIL sign-in %s\n", p); return 1; }
    if (!maySendDeviceId(QUrl(api + "user/me"), true)) { puts("FAIL account"); return 1; }
    puts("PASS privacy");
}
