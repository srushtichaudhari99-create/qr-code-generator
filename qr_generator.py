import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple

import qrcode
from PIL import Image, ImageColor


ERROR_LEVEL_MAP: Dict[str, int] = {
    "L": qrcode.constants.ERROR_CORRECT_L,
    "M": qrcode.constants.ERROR_CORRECT_M,
    "Q": qrcode.constants.ERROR_CORRECT_Q,
    "H": qrcode.constants.ERROR_CORRECT_H,
}


@dataclass
class QRConfig:
    payload: str
    fill_color: str = "black"
    back_color: str = "white"
    border: int = 4
    box_size: int = 10
    error_level: str = "M"


def _escape_wifi_field(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace(":", "\\:")
    )


def build_wifi_payload(ssid: str, password: str = "", security: str = "WPA", hidden: bool = False) -> str:
    clean_ssid = ssid.strip()
    if not clean_ssid:
        raise ValueError("Wi-Fi SSID cannot be empty.")

    sec = security.strip().upper()
    if sec in ("NONE", "OPEN", "NOPASS", ""):
        sec = "nopass"
        pwd_part = ""
    elif sec in ("WPA", "WPA2", "WPA3", "WPA/WPA2"):
        sec = "WPA"
        pwd_part = f"P:{_escape_wifi_field(password)};"
    elif sec == "WEP":
        pwd_part = f"P:{_escape_wifi_field(password)};"
    else:
        raise ValueError("Unsupported Wi-Fi security type. Use WPA, WEP, or nopass.")

    hidden_flag = "H:true;" if hidden else ""
    return f"WIFI:T:{sec};S:{_escape_wifi_field(clean_ssid)};{pwd_part}{hidden_flag};"


def build_vcard_payload(
    full_name: str,
    phone: str = "",
    email: str = "",
    org: str = "",
    title: str = "",
    url: str = "",
    address: str = "",
) -> str:
    name = full_name.strip()
    if not name:
        raise ValueError("Contact name is required for a vCard.")

    parts = name.split()
    first = parts[0]
    last = " ".join(parts[1:]) if len(parts) > 1 else ""

    lines = [
        "BEGIN:VCARD",
        "VERSION:3.0",
        f"N:{last};{first};;;",
        f"FN:{name}",
    ]
    if org.strip():
        lines.append(f"ORG:{org.strip()}")
    if title.strip():
        lines.append(f"TITLE:{title.strip()}")
    if phone.strip():
        lines.append(f"TEL;TYPE=CELL:{phone.strip()}")
    if email.strip():
        lines.append(f"EMAIL;TYPE=INTERNET:{email.strip()}")
    if url.strip():
        formatted_url = normalize_url(url.strip())
        lines.append(f"URL:{formatted_url}")
    if address.strip():
        lines.append(f"ADR;TYPE=HOME:;;{address.strip()};;;;")
    lines.append("END:VCARD")
    return "\n".join(lines)


def normalize_url(raw_url: str) -> str:
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("Website URL cannot be empty.")
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", cleaned):
        cleaned = f"https://{cleaned}"
    return cleaned


def _validate_color(color_value: str, label: str) -> Tuple[int, int, int]:
    cleaned = color_value.strip()
    if not cleaned:
        raise ValueError(f"{label} cannot be empty.")
    try:
        rgb = ImageColor.getrgb(cleaned)
        return (rgb[0], rgb[1], rgb[2])
    except ValueError as exc:
        raise ValueError(
            f"Invalid {label} '{color_value}'. Use a color name (e.g., black, navy) or hex code (e.g., #1A2B3C)."
        ) from exc


def generate_qr_image(config: QRConfig) -> Image.Image:
    if not config.payload or not config.payload.strip():
        raise ValueError("QR code content cannot be empty.")

    level_key = config.error_level.strip().upper()
    if level_key not in ERROR_LEVEL_MAP:
        raise ValueError("Error correction level must be one of: L, M, Q, H.")

    if isinstance(config.border, bool) or not isinstance(config.border, int) or config.border < 0:
        raise ValueError("Border thickness must be a non-negative integer.")

    if isinstance(config.box_size, bool) or not isinstance(config.box_size, int) or config.box_size < 1:
        raise ValueError("Box size must be a positive integer.")

    fg_rgb = _validate_color(config.fill_color, "fill color")
    bg_rgb = _validate_color(config.back_color, "background color")

    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_LEVEL_MAP[level_key],
        box_size=config.box_size,
        border=config.border,
    )
    qr.add_data(config.payload)
    qr.make(fit=True)

    pil_img = qr.make_image(fill_color=fg_rgb, back_color=bg_rgb).get_image()
    return pil_img.convert("RGB")


def save_qr_image(image: Image.Image, filepath: str, fmt: Optional[str] = None) -> Path:
    path = Path(filepath.strip())
    if not str(path):
        raise ValueError("Output file path cannot be empty.")

    target_fmt = (fmt or path.suffix.lstrip(".") or "PNG").upper()
    if target_fmt == "JPG":
        target_fmt = "JPEG"
    if target_fmt not in ("PNG", "JPEG"):
        raise ValueError("Unsupported image format. Please save as PNG or JPEG/JPG.")

    if not path.suffix:
        ext = ".jpg" if target_fmt == "JPEG" else ".png"
        path = path.with_suffix(ext)

    if path.parent and str(path.parent) != ".":
        path.parent.mkdir(parents=True, exist_ok=True)

    save_kwargs = {"quality": 95} if target_fmt == "JPEG" else {}
    image.convert("RGB").save(path, format=target_fmt, **save_kwargs)
    return path


def _prompt_with_default(prompt: str, default: str = "", required: bool = False) -> str:
    while True:
        val = input(prompt).strip()
        if val:
            return val
        if not required:
            return default
        print("  [Error] This field is required.")


def _prompt_int(prompt: str, default: int, min_val: int = 0) -> int:
    while True:
        raw = input(prompt).strip()
        if raw == "":
            return default
        try:
            num = int(raw)
            if num < min_val:
                print(f"  [Error] Enter a number >= {min_val}.")
                continue
            return num
        except ValueError:
            print("  [Error] Enter a valid integer.")


def run_cli() -> None:
    print("=== Customizable QR Code Generator ===")
    print("Select input type:")
    print("  1. Plain Text")
    print("  2. Website URL")
    print("  3. Wi-Fi Credentials")
    print("  4. vCard Contact")

    while True:
        choice = input("Choice (1-4): ").strip()
        if choice in ("1", "2", "3", "4"):
            break
        print("  [Error] Choose 1, 2, 3, or 4.")

    try:
        if choice == "1":
            payload = _prompt_with_default("Enter text: ", required=True)
        elif choice == "2":
            raw_url = _prompt_with_default("Enter website URL: ", required=True)
            payload = normalize_url(raw_url)
        elif choice == "3":
            ssid = _prompt_with_default("Wi-Fi SSID (network name): ", required=True)
            sec = _prompt_with_default("Security (WPA / WEP / nopass) [WPA]: ", default="WPA")
            pwd = "" if sec.lower() == "nopass" else _prompt_with_default("Wi-Fi password: ", default="")
            hidden_ans = _prompt_with_default("Hidden network? (y/n) [n]: ", default="n").lower()
            payload = build_wifi_payload(ssid=ssid, password=pwd, security=sec, hidden=hidden_ans == "y")
        else:
            name = _prompt_with_default("Full name: ", required=True)
            phone = _prompt_with_default("Phone number: ", default="")
            email = _prompt_with_default("Email address: ", default="")
            org = _prompt_with_default("Organization/Company: ", default="")
            title = _prompt_with_default("Job title: ", default="")
            url = _prompt_with_default("Website URL: ", default="")
            address = _prompt_with_default("Address: ", default="")
            payload = build_vcard_payload(
                full_name=name,
                phone=phone,
                email=email,
                org=org,
                title=title,
                url=url,
                address=address,
            )

        fill_color = _prompt_with_default("QR fill color (name or #hex) [black]: ", default="black")
        back_color = _prompt_with_default("Background color (name or #hex) [white]: ", default="white")
        border = _prompt_int("Border thickness (modules) [4]: ", default=4, min_val=0)
        box_size = _prompt_int("Box size (pixels per module) [10]: ", default=10, min_val=1)

        while True:
            err_lvl = _prompt_with_default("Error correction (L / M / Q / H) [M]: ", default="M").upper()
            if err_lvl in ERROR_LEVEL_MAP:
                break
            print("  [Error] Choose L, M, Q, or H.")

        img = generate_qr_image(
            QRConfig(
                payload=payload,
                fill_color=fill_color,
                back_color=back_color,
                border=border,
                box_size=box_size,
                error_level=err_lvl,
            )
        )

        out_name = _prompt_with_default("Output filename (e.g., my_qr.png or my_qr.jpg) [qr_code.png]: ", default="qr_code.png")
        saved_path = save_qr_image(img, out_name)
        print(f"QR code saved to: {saved_path.resolve()}")
    except ValueError as err:
        print(f"[Error] {err}")


def run_gui() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from PIL import ImageTk

    root = tk.Tk()
    root.title("QR Code Generator")
    root.geometry("820x620")

    container = ttk.Frame(root, padding=12)
    container.pack(fill="both", expand=True)

    left = ttk.Frame(container)
    left.pack(side="left", fill="both", expand=True, padx=(0, 12))

    right = ttk.LabelFrame(container, text="Preview", padding=10)
    right.pack(side="right", fill="both", expand=True)

    mode_var = tk.StringVar(value="Text")
    ttk.Label(left, text="Content Type:").pack(anchor="w")
    mode_combo = ttk.Combobox(
        left,
        textvariable=mode_var,
        values=["Text", "URL", "Wi-Fi", "vCard"],
        state="readonly",
        width=18,
    )
    mode_combo.pack(anchor="w", pady=(2, 8))

    fields_container = ttk.Frame(left)
    fields_container.pack(fill="both", expand=True)

    # Mode-specific widgets
    text_entry = tk.Text(fields_container, height=5, width=42)
    url_var = tk.StringVar(value="")
    ssid_var = tk.StringVar(value="")
    pwd_var = tk.StringVar(value="")
    sec_var = tk.StringVar(value="WPA")
    hidden_var = tk.BooleanVar(value=False)

    vcard_name_var = tk.StringVar(value="")
    vcard_phone_var = tk.StringVar(value="")
    vcard_email_var = tk.StringVar(value="")
    vcard_org_var = tk.StringVar(value="")
    vcard_url_var = tk.StringVar(value="")

    def render_mode_fields(*_args: object) -> None:
        for widget in fields_container.winfo_children():
            widget.pack_forget()

        mode = mode_var.get()
        if mode == "Text":
            ttk.Label(fields_container, text="Enter Text:").pack(anchor="w")
            text_entry.pack(fill="both", expand=True, pady=(2, 6))
        elif mode == "URL":
            ttk.Label(fields_container, text="Website URL:").pack(anchor="w")
            ttk.Entry(fields_container, textvariable=url_var, width=44).pack(anchor="w", pady=(2, 6))
        elif mode == "Wi-Fi":
            ttk.Label(fields_container, text="Wi-Fi SSID:").pack(anchor="w")
            ttk.Entry(fields_container, textvariable=ssid_var, width=36).pack(anchor="w", pady=(2, 4))
            ttk.Label(fields_container, text="Password:").pack(anchor="w")
            ttk.Entry(fields_container, textvariable=pwd_var, width=36).pack(anchor="w", pady=(2, 4))
            ttk.Label(fields_container, text="Security (WPA / WEP / nopass):").pack(anchor="w")
            ttk.Combobox(
                fields_container,
                textvariable=sec_var,
                values=["WPA", "WEP", "nopass"],
                state="readonly",
                width=14,
            ).pack(anchor="w", pady=(2, 4))
            ttk.Checkbutton(fields_container, text="Hidden Network", variable=hidden_var).pack(anchor="w", pady=(2, 4))
        elif mode == "vCard":
            for lbl, var in [
                ("Full Name*:", vcard_name_var),
                ("Phone:", vcard_phone_var),
                ("Email:", vcard_email_var),
                ("Organization:", vcard_org_var),
                ("Website:", vcard_url_var),
            ]:
                ttk.Label(fields_container, text=lbl).pack(anchor="w")
                ttk.Entry(fields_container, textvariable=var, width=40).pack(anchor="w", pady=(1, 3))

    mode_combo.bind("<<ComboboxSelected>>", render_mode_fields)
    render_mode_fields()

    # Customization options
    custom_frame = ttk.LabelFrame(left, text="Customization", padding=8)
    custom_frame.pack(fill="x", pady=(6, 8))

    fill_var = tk.StringVar(value="")
    back_var = tk.StringVar(value="")
    border_var = tk.StringVar(value="")
    error_var = tk.StringVar(value="M")

    ttk.Label(custom_frame, text="Fill Color:").grid(row=0, column=0, sticky="w")
    ttk.Entry(custom_frame, textvariable=fill_var, width=14).grid(row=0, column=1, padx=(4, 10), pady=2)

    ttk.Label(custom_frame, text="BG Color:").grid(row=0, column=2, sticky="w")
    ttk.Entry(custom_frame, textvariable=back_var, width=14).grid(row=0, column=3, padx=4, pady=2)

    ttk.Label(custom_frame, text="Border:").grid(row=1, column=0, sticky="w")
    ttk.Entry(custom_frame, textvariable=border_var, width=14).grid(row=1, column=1, padx=(4, 10), pady=2)

    ttk.Label(custom_frame, text="Error Level:").grid(row=1, column=2, sticky="w")
    ttk.Combobox(
        custom_frame,
        textvariable=error_var,
        values=["L", "M", "Q", "H"],
        state="readonly",
        width=11,
    ).grid(row=1, column=3, padx=4, pady=2)

    preview_label = ttk.Label(right, text="Generated QR preview will appear here", anchor="center")
    preview_label.pack(fill="both", expand=True)

    current_image: Optional[Image.Image] = None
    tk_preview_ref: Optional[ImageTk.PhotoImage] = None

    def collect_payload() -> str:
        mode = mode_var.get()
        if mode == "Text":
            content = text_entry.get("1.0", "end").strip()
            if not content:
                raise ValueError("Please enter text for the QR code.")
            return content
        if mode == "URL":
            return normalize_url(url_var.get())
        if mode == "Wi-Fi":
            return build_wifi_payload(
                ssid=ssid_var.get(),
                password=pwd_var.get(),
                security=sec_var.get(),
                hidden=hidden_var.get(),
            )
        return build_vcard_payload(
            full_name=vcard_name_var.get(),
            phone=vcard_phone_var.get(),
            email=vcard_email_var.get(),
            org=vcard_org_var.get(),
            url=vcard_url_var.get(),
        )

    def on_generate() -> None:
        nonlocal current_image, tk_preview_ref
        try:
            payload = collect_payload()
            border_raw = border_var.get().strip()
            border_val = int(border_raw) if border_raw else 4

            img = generate_qr_image(
                QRConfig(
                    payload=payload,
                    fill_color=fill_var.get().strip() or "black",
                    back_color=back_var.get().strip() or "white",
                    border=border_val,
                    box_size=10,
                    error_level=error_var.get(),
                )
            )
            current_image = img
            display_img = img.copy()
            display_img.thumbnail((320, 320))
            tk_preview_ref = ImageTk.PhotoImage(display_img)
            preview_label.configure(image=tk_preview_ref, text="")
        except Exception as exc:
            messagebox.showerror("QR Generation Error", str(exc))

    def on_save() -> None:
        if current_image is None:
            on_generate()
        if current_image is None:
            return
        file_path = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG Image", "*.png"), ("JPEG Image", "*.jpg;*.jpeg")],
        )
        if not file_path:
            return
        try:
            saved = save_qr_image(current_image, file_path)
            messagebox.showinfo("Saved", f"QR code saved to:\n{saved}")
        except Exception as exc:
            messagebox.showerror("Save Error", str(exc))

    btn_row = ttk.Frame(left)
    btn_row.pack(fill="x")
    ttk.Button(btn_row, text="Generate QR", command=on_generate).pack(side="left", padx=(0, 8))
    ttk.Button(btn_row, text="Save PNG / JPEG", command=on_save).pack(side="left")

    root.mainloop()


if __name__ == "__main__":
    if "--gui" in sys.argv:
        run_gui()
    else:
        run_cli()