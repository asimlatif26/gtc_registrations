"""Dev tool, not part of the API: 4x logo super-resolution with Real-ESRGAN (RRDBNet, anime 6B), no basicsr.

Needs PyTorch (GPU optional) and RealESRGAN_x4plus_anime_6B.pth (github.com/xinntao/Real-ESRGAN releases v0.2.2.4,
sha256 f872d837d3c90ed2e05227bed711af5671a6fd1c9f7d7e91c911a61f155e99da), kept out of git.
Use for small event/partner logos before the logo pipeline; always prefer an official high-resolution file.

  python3 scripts/upscale_logo.py WEIGHTS.pth OUT_DIR IMG [IMG ...]   -> OUT_DIR/<name>_x4.png
Transparent images: RGB is upscaled by the network, alpha with Lanczos.
"""

import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from torch import nn


class RDB(nn.Module):
    def __init__(self, nf=64, gc=32):
        super().__init__()
        self.conv1 = nn.Conv2d(nf, gc, 3, 1, 1)
        self.conv2 = nn.Conv2d(nf + gc, gc, 3, 1, 1)
        self.conv3 = nn.Conv2d(nf + 2 * gc, gc, 3, 1, 1)
        self.conv4 = nn.Conv2d(nf + 3 * gc, gc, 3, 1, 1)
        self.conv5 = nn.Conv2d(nf + 4 * gc, nf, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(0.2, inplace=True)

    def forward(self, x):
        x1 = self.lrelu(self.conv1(x))
        x2 = self.lrelu(self.conv2(torch.cat((x, x1), 1)))
        x3 = self.lrelu(self.conv3(torch.cat((x, x1, x2), 1)))
        x4 = self.lrelu(self.conv4(torch.cat((x, x1, x2, x3), 1)))
        x5 = self.conv5(torch.cat((x, x1, x2, x3, x4), 1))
        return x5 * 0.2 + x


class RRDB(nn.Module):
    def __init__(self, nf=64, gc=32):
        super().__init__()
        self.rdb1, self.rdb2, self.rdb3 = RDB(nf, gc), RDB(nf, gc), RDB(nf, gc)

    def forward(self, x):
        return self.rdb3(self.rdb2(self.rdb1(x))) * 0.2 + x


class RRDBNet(nn.Module):
    def __init__(self, nb=6, nf=64, gc=32):
        super().__init__()
        self.conv_first = nn.Conv2d(3, nf, 3, 1, 1)
        self.body = nn.Sequential(*[RRDB(nf, gc) for _ in range(nb)])
        self.conv_body = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_up1 = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_up2 = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_hr = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_last = nn.Conv2d(nf, 3, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(0.2, inplace=True)

    def forward(self, x):
        feat = self.conv_first(x)
        feat = feat + self.conv_body(self.body(feat))
        feat = self.lrelu(self.conv_up1(F.interpolate(feat, scale_factor=2, mode="nearest")))
        feat = self.lrelu(self.conv_up2(F.interpolate(feat, scale_factor=2, mode="nearest")))
        return self.conv_last(self.lrelu(self.conv_hr(feat)))


def main():
    weights, out_dir, *imgs = sys.argv[1:]
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    sd = torch.load(weights, map_location="cpu", weights_only=True)
    net = RRDBNet(nb=6)
    net.load_state_dict(sd.get("params_ema", sd.get("params", sd)), strict=True)
    net.eval().to(dev)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for p in map(Path, imgs):
        im = Image.open(p)
        alpha = im.getchannel("A") if "A" in im.getbands() else None
        rgb = im.convert("RGB")
        t = torch.from_numpy(np.array(rgb)).permute(2, 0, 1).float().div(255).unsqueeze(0).to(dev)
        with torch.no_grad():
            y = net(t).clamp(0, 1).squeeze(0).permute(1, 2, 0).mul(255).round().byte().cpu().numpy()
        res = Image.fromarray(y)
        if alpha is not None:
            res.putalpha(alpha.resize(res.size, Image.LANCZOS))
        dst = out / f"{p.stem}_x4.png"
        res.save(dst)
        print(f"{p.name}: {im.size} -> {res.size} on {dev} -> {dst}")


if __name__ == "__main__":
    main()
