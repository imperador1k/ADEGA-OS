"""Static catalogue. The bridge reads the first and last fields of each entry."""
from datetime import datetime
import shutil
import subprocess

RESTRICTED_FIREFOX = '/opt/adega-kiosk-pilot/firefox-restricted/firefox'


def web(url):
    return [RESTRICTED_FIREFOX, '--no-remote', '--kiosk', '--new-window', url]


# Name, description, illustration, surface, light, ink, argv.
APPS = {
    'kodi': ('Kodi', 'Cinema e séries', 'film', '#192831', '#345768', '#9ad9ef', ['kodi']),
    'spotify': ('Spotify', 'Música e playlists', 'record', '#122b23', '#29583f', '#91e7ad', ['flatpak', 'run', 'com.spotify.Client']),
    'youtube': ('YouTube', 'Vídeos e diretos', 'video', '#36191a', '#752c28', '#ff9988', web('https://www.youtube.com/')),
    'steam': ('Steam', 'Big Picture', 'gamepad', '#181f30', '#364967', '#a8c9f2', ['steam', '-bigpicture']),
    'rtp': ('RTP Play', 'Televisão em direto', 'tv', '#152727', '#285056', '#93d2d3', web('https://www.rtp.pt/play/direto')),
    'radio': ('Rádio', 'Estações do mundo', 'radio', '#332318', '#674127', '#edb880', web('https://www.radio-browser.info/')),
    'lutris': ('Lutris', 'Jogos para PC', 'joystick', '#30211d', '#633a32', '#e4a494', ['lutris']),
    'retroarch': ('RetroArch', 'Clássicos retro', 'arcade', '#28202a', '#503946', '#e1aec4', ['retroarch']),
    'sic': ('OPTO SIC', 'Programas da SIC', 'tv', '#39251a', '#624028', '#edb880', web('https://opto.sic.pt/')),
    'tvi': ('TVI Player', 'Programas da TVI', 'tv', '#321d20', '#692b2a', '#ff9988', web('https://tviplayer.iol.pt/')),
    'vlc': ('VLC', 'Ficheiros locais', 'cone', '#39251a', '#624028', '#edb880', ['vlc']),
    'antena': ('Antena 1', 'Rádio em direto', 'antenna', '#192831', '#345768', '#9ad9ef', web('https://www.rtp.pt/play/direto/antena1')),
    'kodi_music': ('Kodi', 'Biblioteca de música', 'record', '#192831', '#345768', '#9ad9ef', ['kodi']),
    'iron_thumbs': ("Iron Thumbs", "Minijogos com telemóveis", "gamepad", "#493323", "#795034", "#f4ce98", web("https://ironthumbs.com/")),
    'gartic_tv': ("Gartic TV", "Desenhos na televisão", "video", "#263b31", "#426c51", "#b1dfbe", web("https://gartic.tv/")),
    'gartic_phone': ("Gartic Phone", "Desenhos e mensagens", "joystick", "#292c46", "#484d79", "#c9caff", web("https://garticphone.com/pt")),
    'poyo': ("Poyo", "Jogos de grupo", "gamepad", "#392b32", "#69445a", "#f2b8d5", web("https://poyo.tv/")),
    'party_jam': ("Party Jam", "Quizzes e desafios", "radio", "#493323", "#795034", "#f4ce98", web("https://partyjam.tv/en")),
    'joto_party': ("JoTo Party", "Jogos de festa", "arcade", "#263b31", "#426c51", "#b1dfbe", web("https://joto.games/party")),
    'playing_cards': ("PlayingCards.io", "Mesa virtual", "gamepad", "#292c46", "#484d79", "#c9caff", web("https://playingcards.io/")),
    'codenames': ("Codenames", "Palavras em equipa", "arcade", "#392b32", "#69445a", "#f2b8d5", web("https://codenames.game/")),
    'roomful_bingo': ("Roomful Bingo", "Bingo em família", "radio", "#493323", "#795034", "#f4ce98", web("https://roomfulgames.com/bingo/")),
    'roomful_cards': ("Roomful Cards", "Cartas com amigos", "joystick", "#263b31", "#426c51", "#b1dfbe", web("https://roomfulgames.com/cards/")),
}

# Stable page key, menu text, image, eyebrow, two-part headline, deck, shelf, IDs.
PAGES = {
    'Home': ('Início', 'sala', '', 'A casa é ', 'tua.', 'Boa música, bons jogos e a melhor companhia.', 'Acesso rápido',
             ('kodi', 'spotify', 'youtube', 'steam', 'rtp', 'radio', 'lutris', 'retroarch')),
    'Television': ('Ver', 'cinema', 'NO GRANDE ECRÃ', 'Luzes ', 'baixas.', 'Dos canais em direto aos teus filmes preferidos.', 'Televisão e cinema',
                   ('rtp', 'sic', 'tvi', 'youtube', 'kodi', 'vlc')),
    'Music': ('Ouvir', 'musica', 'MÚSICA E RÁDIO', 'Dá o ', 'tom.', 'Escolhe a banda sonora deste momento.', 'Onde queres ouvir?',
              ('spotify', 'radio', 'antena', 'kodi_music')),
    'Gaming': ('Jogar', 'xadrez', 'TEMPO DE JOGAR', 'É a tua ', 'vez.', 'Do primeiro comando à última partida.', 'Escolhe a plataforma',
               ('steam', 'lutris', 'retroarch')),
    'Party': ('Festa', 'xadrez', 'JOGOS EM GRUPO', 'A festa ', 'começa.', 'Abre um jogo e junta os telemóveis.', 'Jogos de festa',
              ('iron_thumbs', 'gartic_tv', 'gartic_phone', 'poyo', 'party_jam', 'joto_party')),
    'Cards': ('Cartas', 'xadrez', 'À VOLTA DA MESA', 'A tua ', 'jogada.', 'Cartas, palavras e bingo em companhia.', 'Cartas e tabuleiro',
              ('playing_cards', 'codenames', 'roomful_bingo', 'roomful_cards')),
}
DAYS = ('Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo')
MONTHS = 'jan fev mar abr mai jun jul ago set out nov dez'.split()


def clock_text(now: datetime):
    greeting = 'BOM DIA' if 6 <= now.hour < 12 else 'BOA TARDE' if 12 <= now.hour < 19 else 'BOA NOITE'
    return greeting, now.strftime('%H:%M'), f'{DAYS[now.weekday()]}, {now.day} {MONTHS[now.month - 1]}'


def installed():
    found = {key: bool(shutil.which(app[-1][0])) for key, app in APPS.items()}
    if found['spotify']:
        try:
            found['spotify'] = subprocess.run(
                ['flatpak', 'info', 'com.spotify.Client'], timeout=2, check=False,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        except (OSError, subprocess.SubprocessError):
            pass  # Unknown. Let the launch itself provide a definitive error.
    return found
