"""Let Django talk to MySQL through PyMySQL.

PyMySQL is written in pure Python, so it installs on Windows with a plain
`pip install` (the usual `mysqlclient` driver needs C build tools).
Django expects the `MySQLdb` module, so PyMySQL pretends to be it.
"""
import pymysql

# Django 5.2 checks the driver's version number and asks for 2.2.1 or newer.
# PyMySQL reports its own, lower, number, so we report the one Django expects.
pymysql.version_info = (2, 2, 1, 'final', 0)
pymysql.install_as_MySQLdb()
