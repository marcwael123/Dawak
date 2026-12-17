# Dawak frontend container verification

The redesign was compared with the previous frontend at `edc0753` using separate loopback-only Compose projects and disposable PostgreSQL storage. Both used Nginx 1.31.10, Gunicorn 27.0.1 and PostgreSQL 16.16. The verification captured 15 desktop and 15 mobile pages. Live HTTPS covered authentication, CSRF, role authorization, inventory, reservations, medication approval and pharmacy rejection. During a controlled database outage, liveness returned 200, readiness returned 503, and readiness recovered after PostgreSQL restarted.

## WebP fix and final results

The first containerized run passed 76 of 77 tests. Python on the slim Linux image did not recognize `.webp`, so Flask sent both logo files as `application/octet-stream`. The Flask factory now registers `.webp` as `image/webp` using Python's standard `mimetypes` module. The assets and the MIME assertion were preserved.

The application was rebuilt as `sha256:f429e6f1c13970989f98bef1b8a3f23794fa35207406868460e69582254305a6`. Certificate-verified requests through Nginx returned HTTP 200, the expected MIME type, and `X-Content-Type-Options: nosniff` for each asset. Each response body matched the corresponding local file byte for byte.

| Asset | Verified MIME type | Bytes |
| --- | --- | ---: |
| Full wordmark | `image/webp` | 90,256 |
| D symbol | `image/webp` | 30,250 |
| Favicon | `image/png` | 5,968 |
| Stylesheet | `text/css` | 10,456 |

`pwsh -NoProfile -File scripts/test-production-local.ps1 -Image dawak-web:front-final-redesign` passed **77 tests in 10.454 seconds** and **three additional restricted-role workflows in 1.299 seconds**. The document workflows used simulated storage. The disposable Compose project, network, database volume, and temporary environment file were removed. The existing Dawak stacks remained running.

## Local performance comparison

| Measure | Previous frontend | Redesign |
| --- | ---: | ---: |
| Application image | 269,178,978 B | 269,471,509 B after the MIME fix |
| Median idle web / Nginx / PostgreSQL memory | 100.8 / 18.57 / 43.43 MiB | 101.5 / 18.61 / 36.55 MiB |
| Stylesheet | 3,449 B | 10,456 B |
| Median HTTPS response time, home / login / search / CSS | 5.79 / 5.16 / 16.80 / 5.42 ms | 5.35 / 5.58 / 16.09 / 6.92 ms |

The timing and memory comparisons are from the initial containerized verification. Timing used 30 requests per endpoint and build with a new TLS connection for each request. Idle memory used three samples. These are local request measurements. The MIME retest rebuilt the image and rechecked HTTPS and the suite. No live AWS verification ran.
