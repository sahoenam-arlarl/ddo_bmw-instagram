#!/bin/bash
# GitHub Actions에 영상 도구를 설치한다. 설치 서버가 가끔 응답 없이 멈춰 시간 제한을 두고 세 번까지 시도한다
for n in 1 2 3; do
  sudo dpkg --configure -a
  sudo timeout -k 10 150 apt-get -o Acquire::Retries=2 -o Acquire::http::Timeout=20 update -qq
  sudo timeout -k 10 240 apt-get -o Acquire::Retries=2 -o Acquire::http::Timeout=20 install -y -qq ffmpeg python3-pil python3-numpy && exit 0
  echo "영상 도구 설치 실패 ($n번째)"
done
exit 1
