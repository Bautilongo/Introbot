from flask import Flask, render_template

app = Flask(__name__)

@app.route("/")
def dashboard():
    # Datos simulados; estos se deberían pedir al bot por API o DB
    return render_template("dashboard.html", orales_hoy=12, intros_activas=1, estado_bot="🟢 En línea")

@app.route("/ayuda")
def ayuda():
    return "<h2>Acá iría la ayuda general</h2>"

if __name__ == "__main__":
    app.run(port=8080)
