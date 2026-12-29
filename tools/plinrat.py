import datetime
import re

from pair.models import Player

# country code, name, games played, rating
LINE_RE = re.compile(r'^(?P<name>.*?\S)\s+(?P<games>\d+)\s+(?P<rating>\d+)\b')


def old_rating(fname):
    '''
    Process the contents of an RT2 file.

    The RT2 file contains the ratings used by the tournament director at the start
    of a tournament. The first line is a header that ends with the date of
    the list as YYYYMMDD, it is followed by one line per player: the country
    in columns 6-8, then from column 10 the name, the number of games and the
    rating.

    The national rating of the players is updated, unless what we have is
    more recent than the file. Returns the number of players updated.
    '''
    updated = 0
    with open(fname) as f:
        header = f.readline().split()
        if not header:
            raise ValueError('{0} is empty'.format(fname))
        try:
            list_date = datetime.datetime.strptime(header[-1], '%Y%m%d').date()
        except ValueError:
            raise ValueError('{0} does not start with a dated header'.format(fname))

        for line in f:
            match = LINE_RE.match(line[9:].rstrip())
            if not match:
                continue

            country = line[5:8].strip() or 'SL'
            player, _ = Player.get_by_name(match.group('name'), country=country)
            if player is None:
                continue
            if player.last_national and player.last_national > list_date:
                continue

            player.national_rating = int(match.group('rating'))
            player.national_games = int(match.group('games'))
            player.last_national = list_date
            player.save()
            updated += 1

    return updated
