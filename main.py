
import yt_dlp, subprocess, gspread, os
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.auth.transport.requests import Request

SHEET_ID = "1wa9PQYrns28alrGSgye2LvC47Q-_piKNRfPiHseBFWU"
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/youtube.upload",
#    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive"
]

def get_credentials():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
#            creds = flow.run_local_server(port=0)
            flow.redirect_uri = "urn:ietf:wg:oauth:2.0:oob"
            auth_url, _ = flow.authorization_url(prompt="consent")
            print("\n--- LOGIN GOOGLE ---")
            print("Buka URL ini di browser laptop/HP kamu:")
            print(auth_url)
            code = input("\nSetelah login, paste kode yang muncul di sini: ")
            flow.fetch_token(code=code)
            creds = flow.credentials
        with open("token.json", "w") as f:
            f.write(creds.to_json())
    return creds


def download_video(url, output_path):
    ydl_opts = {
        "format": "bestvideo[height<=1080]+bestaudio/best",
        "outtmpl": output_path,
        "merge_output_format": "mp4",
        "retries": 10,              # Retry 10x kalau gagal
        "fragment_retries": 10,     # Retry per fragment
        "retry_sleep_functions": {"http": lambda n: 5},  # Tunggu 5 detik sebelum retry
        "socket_timeout": 30,       # Timeout per request
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

def parse_time(t):
    """Convert berbagai format waktu ke HH:MM:SS"""
    t = str(t).strip()
    parts = t.split(":")
    if len(parts) == 1:
        # Hanya detik: "30" -> "00:00:30"
        return f"00:00:{int(parts[0]):02d}"
    elif len(parts) == 2:
        # Menit:detik: "1:30" -> "00:01:30"
        return f"00:{int(parts[0]):02d}:{int(parts[1]):02d}"
    elif len(parts) == 3:
        # Sudah lengkap: "00:01:30" -> "00:01:30"
        return f"{int(parts[0]):02d}:{int(parts[1]):02d}:{int(parts[2]):02d}"
    return t


def cut_video(input_path, start, end, output_path):
    subprocess.run([
        "ffmpeg", "-y",
        "-i", input_path,
        "-ss", start,
        "-to", end,
        "-c", "copy",          # No re-encode, super cepat!
        output_path
    ], check=True)

def upload_to_youtube(creds, file_path, title, description, tags):
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags.split(","),
            "categoryId": "22"
        },
        "status": {"privacyStatus": "public"}
    }
    media = MediaFileUpload(file_path, chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    return response["id"]

def main():
    creds = get_credentials()
    gc = gspread.authorize(creds)
    sheet = gc.open_by_key(SHEET_ID).sheet1
    rows = sheet.get_all_records()
    print(f"Total baris terbaca: {len(rows)}")  # tambah ini
    print(f"Baris pertama: {rows[0] if rows else 'KOSONG'}")  # tambah ini
    os.makedirs("downloads", exist_ok=True)
    os.makedirs("output", exist_ok=True)

    for i, row in enumerate(rows, start=2):  # Row 2 = data pertama (row 1 = header)
        if row["status"] not in ("pending",""):
            continue

        print(f"Processing: {row['title']}")
        sheet.update_cell(i, 7, "processing")  # Kolom status

        try:
            raw_path = f"downloads/raw_{i}.mp4"
            clip_path = f"output/clip_{i}.mp4"

            download_video(row["youtube_url"], raw_path)
            cut_video(raw_path, row["start_time"], row["end_time"], clip_path)
            video_id = upload_to_youtube(creds, clip_path, row["title"], row["description"], row["tags"])

            sheet.update_cell(i, 7, f"done - https://youtu.be/{video_id}")
            os.remove(raw_path)
            os.remove(clip_path)

        except Exception as e:
            sheet.update_cell(i, 7, f"error: {str(e)}")
            print(f"Error: {e}")

if __name__ == "__main__":
    main()
