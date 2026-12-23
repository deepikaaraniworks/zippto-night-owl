# Zippto Night Owl: are late-night orders making or losing money?

Analysis of 16 weeks of orders, plus a "Night Decision Desk" dashboard.

## Run
    python src/clean.py <dataset folder> outputs
    python src/margin.py <dataset folder> outputs
    python src/answers.py <dataset folder> outputs
    python src/experiment.py <dataset folder> outputs
    python src/scorecard.py <dataset folder> outputs
    python src/build_dashboard_data.py <dataset folder> outputs
    streamlit run src/app.py
