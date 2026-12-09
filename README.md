# Flight Path Optimizer

A web application for optimizing flight paths through KML/KMZ waypoints using TSP algorithms.

## Features

- Upload KML/KMZ files with waypoint data
- Choose between flying (straight-line) and driving (road-based) route optimization
- Set custom start and end points
- Add optional stop points along the route
- Interactive satellite map (MapLibre with free Esri imagery, no account needed)
- Download optimized route as KML file

## Run it (no account or token needed)

You need Python 3.10 or newer and an internet connection.

```bash
git clone https://github.com/MahmoudAli7/flightpath
cd flightpath
pip install -r requirements.txt
python app.py
```

Your browser opens the app. If port 5000 is busy (on a Mac, AirPlay uses it),
the app picks the next free port and prints the address. On a Mac, use `pip3`
and `python3` if `pip` or `python` is not found.

### Optional: Mapbox token

Without a token, driving-mode road miles come from the free OpenStreetMap
routing server (OSRM). With a token, they come from Mapbox, as before. The two
can differ slightly. Flying mode and the route order are the same either way.
To use Mapbox, copy `.env.example` to `.env` and set `MAPBOX_ACCESS_TOKEN`
(get one at https://account.mapbox.com/access-tokens/).

## Host it on GitHub Pages (no server)

In the repo on GitHub, open Settings → Pages, choose "Deploy from a branch",
pick `main` and `/ (root)`, and save. After a minute the app is live at
`https://<your-user>.github.io/flightpath/`.

On a static host, `pyodide-worker.js` runs the same `app.py` and
`shortest_dist.py` in the browser with Pyodide, so routes come out the same as
with `python app.py`. The first route takes a little longer while the browser
downloads Python (about 15 MB, cached afterwards). Driving mode always uses the
free OpenStreetMap router there, since a token would be public.

## Run with Docker

The only prerequisite is [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/MahmoudAli7/flightpath
cd flightpath
docker compose up -d --build
```

Open http://localhost:5001 in your browser. That's it.

Useful commands:

```bash
docker compose logs -f      # follow logs
docker compose ps           # see status / health
docker compose down         # stop and remove the container
docker compose up -d --build  # rebuild after pulling changes
```

> The app listens on port `5000` inside the container and is published on
> `5001` on your machine. Uploaded files and generated KMLs are persisted to the
> `./uploads` and `./generated_kml` folders via Docker volumes.

## Deployment

### Environment Variables

For production deployment, ensure these environment variables are set:

- `MAPBOX_ACCESS_TOKEN` (optional): Your Mapbox API token, for Mapbox road miles
- `FLASK_ENV`: Set to `production`
- `FLASK_DEBUG`: Set to `False`

### Security Notes

- Never commit your `.env` file to version control
- Use environment variables or secure secret management in production
- The Mapbox token is served to the frontend but is necessary for map functionality
- Consider implementing rate limiting for production use

### Docker Deployment (Recommended)

#### Prerequisites
Install Docker Desktop from: https://www.docker.com/products/docker-desktop/

For macOS:
```bash
# Using Homebrew
brew install --cask docker
```

For Ubuntu/Debian:
```bash
# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Add your user to docker group
sudo usermod -aG docker $USER
newgrp docker
```

#### Quick Start
```bash
# Deploy with the automated script
./deploy.sh                 # Development mode (app only)
./deploy.sh production      # Production mode (with nginx)
```

#### Manual Docker Commands
```bash
# Development deployment
docker compose up -d

# Production deployment (with nginx reverse proxy)
docker compose --profile production up -d

# View logs
docker compose logs -f

# Stop containers
docker compose down
```

### Production Deployment 🌍

**For public access, deploy to the cloud in 5 minutes:**

1. **Push to GitHub** (if not already done)
   ```bash
   git add .
   git commit -m "Ready for production"
   git push origin main
   ```

2. **Choose a platform** and deploy:

   **🚄 Railway (Recommended - Easiest)**
   - Visit [railway.app](https://railway.app)
   - Connect GitHub → Deploy
   - Add `MAPBOX_ACCESS_TOKEN` in Variables
   - Get your public URL instantly!

   **🎨 Render (Free Tier Available)**
   - Visit [render.com](https://render.com)
   - Connect GitHub → Web Service
   - Use Docker environment
   - Add environment variables

   **🌊 DigitalOcean App Platform**
   - Use the `.do/app.yaml` configuration
   - Deploy via GitHub integration
   - $5/month for reliable hosting

   **⚡ Heroku**
   - `heroku create your-app-name`
   - `heroku config:set MAPBOX_ACCESS_TOKEN=your_token`
   - `git push heroku main`

3. **Your app is now live!** 🎉
   - Share the public URL with anyone
   - No installation required for users
   - Accessible from any device with internet

📖 **Detailed deployment guide**: See [DEPLOYMENT.md](DEPLOYMENT.md)

#### VPS/Cloud Server (Advanced)
1. Clone the repository
2. Set up environment variables
3. Use Docker deployment or manual setup with Gunicorn
4. Configure reverse proxy (nginx/Apache)

## Usage

1. **Upload KML/KMZ File**: Select your waypoint file
2. **Choose Travel Mode**: Flying (straight-line) or Driving (road-based)
3. **Set Start/End Points**: Click on map or enter coordinates
4. **Add Stops** (Optional): Define intermediate stops
5. **Process**: Click to optimize the route
6. **Download**: Get the optimized KML file

## API Endpoints

- `GET /`: Main application
- `GET /api/config`: Get configuration (including Mapbox token)
- `POST /upload`: Process KML file and optimize route
- `GET /download/<filename>`: Download generated KML files

## License

MIT License 