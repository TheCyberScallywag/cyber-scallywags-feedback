from app.store import Store
if __name__ == '__main__':
    store=Store()
    try:
        store.init()
        print('Graph constraints installed.')
    finally:
        store.close()
