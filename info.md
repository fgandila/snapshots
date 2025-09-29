source env/bin/activate
export GOOGLE_APPLICATION_CREDENTIALS="/home/multiversx/Documents/BIG_QUERY/innate-algebra-470108-q5-144a3f9f41c2.json"
python3 snapshot_fetch.py
python3 snapshot_processor.py