# AGENTS.md — wallpaper-data

Repo static (Cloudflare Pages) chứa sticker + wallpaper dạng WebP và JSON dữ liệu.
- `image/st-*/…`, `image/wp-*/…`, `image/other/…` — ảnh WebP (best + `_thumb`)
- `data/sticker.json`, `data/wallpaper.json` — dữ liệu trỏ ảnh
- `index.html` — gallery tĩnh

## Quy trình tạo sticker mới

Dùng 2 skill `app-asset-generator` + `generating-oneshot-image-prompts` và script `gen_images.py`.

### Batch 10 sticker / pack — `gen_stickers_all.py`

`gen_stickers_all.py` chứa config toàn bộ pack (`ST-06…ST-44`: style + key màu + 10 chủ thể) và
tự gen → cắt nền → despill → resize 480px cho Figma. Chạy theo nhóm pack, resumable:

```bash
python3 gen_stickers_all.py ST-31-places ST-32-travel ST-33-vietnam ST-34-food ST-35-cafe
```

- **Ảnh tham chiếu (`--ref`)**: mặc định BẬT — mỗi pack lấy `image/<pack>/01..04.webp` (4 ảnh gốc,
  inline PNG base64) làm reference để giữ đúng chất liệu/màu/độ bóng của bộ gốc. Tắt: `STICKER_REFS=0`.
- **Despill**: `despill_edges.py` khử viền xanh chroma trên dải pixel bán trong suốt; tự bỏ qua ảnh có
  chủ thể xanh thật (lá, ếch, graffiti). Audit riêng: `python3 despill_edges.py --report`.
- Output: `out/sticker-new/<pack>/01..10.png` (full-res) và `out/sticker-figma/<pack>/06..15.png` (480px).

### Batch 10 wallpaper / pack — `gen_wallpapers_all.py`

`gen_wallpapers_all.py` chứa config 20 pack (`wp-01…wp-20`: style + 10 shot KHÔNG trùng 5 ảnh gốc)
và tự gen 1:1 → crop vuông → 1000×1000 WebP + thumb 333. Chạy theo nhóm pack, resumable:

```bash
python3 gen_wallpapers_all.py wp-01-golden-hour wp-02-misty-mountain wp-03-ocean-coast
WP_REFS=0 python3 gen_wallpapers_all.py wp-17-watercolor wp-19-terrazzo-confetti   # pack abstract
```

- **Ref**: mặc định 4 ảnh gốc `image/<pack>/01..04.webp` (JPEG base64) để giữ chất liệu/ánh sáng.
  `WP_REFS=0` tắt — **bắt buộc với pack abstract** (gradient, glass, paper, watercolor, terrazzo):
  ref làm model lặp lại đúng ảnh mẫu và sinh loạt ảnh gần giống nhau.
- Output: `out/wp-new/<pack>/01..10.webp` (+ `_thumb`).
- **Publish**: `python3 publish_wallpapers.py` → copy thành `image/<pack>/06..15.webp` (+thumb) và
  cập nhật `data/wallpaper.json` (chỉ pack đủ 15 ảnh mới được ghi; giữ format canh cột như cũ).
- **Kiểm tra sau khi gen**: luôn soi contact sheet — gateway đôi khi trả nhầm ảnh của task khác
  (đã gặp 3 lần); xoá file lỗi rồi chạy lại script (chỉ gen lại ảnh thiếu).

### Tạo lẻ từng ảnh

1. **Prompt** (theo `generating-oneshot-image-prompts`): mô tả 1 chủ thể, style "soft 3D clay kawaii"
   (khớp bộ ST hiện có), câu khẳng định (không dùng từ phủ định trong prompt chính), nền chromakey:
   - chủ thể không xanh → key **xanh lá `#00FF00`**
   - chủ thể xanh (lá, cây) → key **hồng cánh sen `#FF00FF`**
   - **Không** ghi "transparent". Kết thúc prompt bằng: nền phẳng đồng nhất `#00FF00` phủ kín khung,
     1 chủ thể ở giữa, chừa lề ~12% mỗi cạnh, cạnh sắc nét.
2. **Generate** qua gateway muse2api:
   ```bash
   python3 gen_images.py "<prompt>" --sizes 1:1 --key dummy --out out/sticker-test
   ```
   (gateway chạy ở `http://127.0.0.1:18610`, model `muse-image`)
3. **Cắt nền**:
   ```bash
   python3 .claude/skills/app-asset-generator/scripts/remove_bg.py <raw.webp> -o out/sticker-test/<name>.png
   ```
   Kiểm tra JSON report (`pass: true`, `fringe_pct`/`key_left_pct` ≈ 0) và xem `_preview.png`.
4. **Dọn dẹp — CHỈ GIỮ ẢNH CUỐI**: sau khi cắt nền xong, **xoá mọi file trung gian**, chỉ giữ lại
   ảnh PNG trong suốt cuối cùng (`<name>.png`). Xoá:
   - ảnh gốc vừa generate (`*.webp`)
   - `<name>_original.png`
   - `<name>_preview.png`
   - `report-*.json`

   ```bash
   find out/sticker-test -type f ! -name '<name>.png' -delete
   ```

Ảnh cuối = PNG trong suốt, đã trim, dùng trực tiếp (đưa vào Figma / chuyển WebP cho repo).

## Templates

Template remote cho app iPhone: `data/template.json` + `image/templates/…` (URL tuyệt đối, base
`https://wallpaper-data.nguyennam-kkb.workers.dev/image`).

Thêm template mới:
1. Export từ Figma vào `out/template-figma/`: `background/tmp-bg-tpl-NN@3x.jpg` (1290×2796, không ảnh/sticker/chữ),
   `thumb/tmp-thumb-tpl-NN@2x.jpg` (860×1864, có ảnh mẫu), `sticker/sticker-<name>@4x.png`, và mục `NN` trong `figma-draft.json`.
   Export từ bản clone góc vuông (cornerRadius 0) để nền phủ kín 4 góc. Sticker lấy từ pack (`04 · Assets`) đặt tên
   `sticker/stPP-NN` trong Figma: `stickerRef` trỏ thẳng `image/st-PP-<pack>/NN.webp` đã online, không cần file `sticker-…@4x.png`.
   Chữ có ư/ơ/ủ/ẩ/ỉ dùng Pacifico (Caveat thiếu các glyph này).
2. Thêm dòng `n, id, name, category, tier` vào `templates.config.json` (`category`: polaroid|collage|seasonal|couples|pets|
   travel|foodie|nature|night-sky|retro|friends|minimal|coquette; `tier`: free|pro). Thể loại mới → thêm vào `CATEGORIES` của `check_templates.py`.
3. `python3 publish_templates.py` (`--dry-run` để xem trước; chạy lại lần 2 phải báo "no changes").
   Sinh `image/templates/<id>/background.jpg` (q88 progressive), `thumb.webp` (q85), `image/templates/stickers/<name>.webp`
   (400×400 alpha, chỉ sticker được dùng) và `data/template.json`.
4. `python3 check_templates.py` — exit 1 nếu có lỗi; phải in OK cho mọi template.
5. Commit (kèm ảnh). Không sửa tay `data/template.json`.

Trường manifest: `version`; mỗi template có `id` (`tpl-…`), `name`, `category`, `tier`, `checksum` (16 hex đầu của
sha256 background+thumb+slots/elements), `thumbnail`, `preview` (để trống), `background`, `slots[{index, rect[x,y,w,h], rotation}]`,
`elements[]` (`kind` text: `text, textStyle` handwritten|script, `textAlign, textColor, center[x,y], scale, rotation, order`;
`kind` sticker: `stickerRef, center, scale, rotation, order`). Toạ độ là tỉ lệ khung 430×932, rotation radian chiều kim đồng hồ dương.
