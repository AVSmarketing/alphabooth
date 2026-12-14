import { useEffect, useState } from "react";
import QRCode from "qrcode";

interface QrCodeBoxProps {
  value: string;
  size?: number;
  caption?: string;
}

/**
 * 100% offline QR code renderer using bundled `qrcode` library (zero external requests).
 */
export function QrCodeBox({ value, size = 180, caption }: QrCodeBoxProps) {
  const [dataUrl, setDataUrl] = useState<string>("");

  useEffect(() => {
    let active = true;
    QRCode.toDataURL(value, {
      width: size,
      margin: 2,
      color: {
        dark: "#0f172a",
        light: "#ffffff",
      },
    })
      .then((url) => {
        if (active) setDataUrl(url);
      })
      .catch(() => {
        if (active) setDataUrl("");
      });
    return () => {
      active = false;
    };
  }, [value, size]);

  return (
    <div className="qr-box">
      {dataUrl ? (
        <img
          src={dataUrl}
          width={size}
          height={size}
          alt={caption ?? "QR Code"}
          className="qr-img"
        />
      ) : (
        <div className="qr-placeholder" style={{ width: size, height: size }}>
          生成二维码...
        </div>
      )}
      {caption && <div className="qr-caption">{caption}</div>}
    </div>
  );
}
