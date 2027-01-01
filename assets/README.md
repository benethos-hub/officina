# Images

`brand/icon.svg` is the icon. Both PNG files in `brand/` are made from it and
from code. A headless Chromium browser renders them: Chrome, Edge or
Chromium.

```
python assets/build.py           # writes both PNG files
python assets/build.py --check   # names what is missing or out of date
```

## Social preview

`brand/social-preview.png` is the image that GitHub shows when somebody shares
a link to the repository. It is 1280 by 640 pixels. `social.py` draws it. The
words, the colours and the place and size of the large cells stand at its top.

The status on the image is one word, `STATUS` in `social.py`. No number of a
version and no date stands on it.

The texts use Segoe UI, a font of Windows that is not part of the repository.
On a machine without it the command takes another font and makes another
image.

GitHub does not read the file from the repository. It is uploaded by hand in
the settings of the repository, as it lies here.
