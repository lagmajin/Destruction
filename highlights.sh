#!/bin/sh
set -eu
cd "$(dirname "$0")"
ffmpeg -v error -y -i domino.mp4 -i closeup.mp4 -i chain.mp4 -i bend.mp4 -i studio.mp4 -filter_complex "
[0:v]setsar=1,fade=t=out:st=7.76:d=0.25[a];
[1:v]scale=1280:720:flags=lanczos,setsar=1,fade=t=in:st=0:d=0.2,fade=t=out:st=13.73:d=0.25[b];
[2:v]scale=1280:720:flags=lanczos,setsar=1,fade=t=in:st=0:d=0.2,fade=t=out:st=6.6:d=0.25[c];
[3:v]scale=1280:720:flags=lanczos,setsar=1,fade=t=in:st=0:d=0.2,fade=t=out:st=8.3:d=0.25[e];
[4:v]setsar=1,fps=60,drawtext=fontfile=/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc:text='2Dの計算結果を立体表示':fontsize=24:fontcolor=white:x=42:y=40,fade=t=in:st=0:d=0.2,fade=t=out:st=7.25:d=0.4[d];
[a][b][c][e][d]concat=n=5:v=1:a=0[out]" -map '[out]' -pix_fmt yuv420p -c:v libx264 -crf 16 -preset fast -threads 4 -movflags +faststart Destruction-demo.mp4
