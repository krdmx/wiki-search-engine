import os
from flask import Flask, jsonify, request
from search_backend import Engine

app = Flask(__name__)
engine = Engine(os.getenv('INDEX_DIR', 'artifacts'), os.getenv('VERSION', 'bm25'),
                os.getenv('SAMPLE') == '1')


@app.get('/search')
def search():
    return jsonify(engine.search(request.args.get('query', '')))


@app.get('/search_body')
def search_body():
    return jsonify(engine.search(request.args.get('query', ''), 'body'))


@app.get('/search_title')
def search_title():
    return jsonify(engine.search(request.args.get('query', ''), 'title'))


@app.get('/search_anchor')
def search_anchor():
    return jsonify(engine.search(request.args.get('query', ''), 'anchor'))


def lookup(values, default):
    ids = request.get_json()
    return jsonify([values.get(int(i), default) if str(i).isdecimal() else default for i in ids])


@app.post('/get_pagerank')
def get_pagerank():
    return lookup(engine.ranks, 0.0)


@app.post('/get_pageview')
def get_pageview():
    return lookup(engine.views, 0)


def run(**options):
    app.run(**options)


if __name__ == '__main__':
    run(host='127.0.0.1', port=8080, debug=False, use_reloader=False)
