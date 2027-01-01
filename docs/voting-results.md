# Voting results

The result app shows the live split between the two options.

The vote page shows the same counts in a Results Board above the vote form. The
vote app gets them from `GET /stats` on the result app. Set `RESULT_URL` if the
result app isn't at `http://result`.
