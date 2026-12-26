#pragma once
#include <QString>
#include <QUrl>

// Guests stay anonymous: the permanent Windows machine id is sent only for a
// signed-in account or when the user explicitly signs in or registers.
namespace LabPrivacy {
inline bool maySendDeviceId(const QUrl &url, bool signedIn) {
    const QString path = url.path();
    return signedIn || path.startsWith("/v1.1/passport/")
           || path.startsWith("/v1.1/user-wallets/signin-dummy");
}
}
