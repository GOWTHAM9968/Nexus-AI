"""Local operator usage summary. Does not display private resume content."""
from web_app import db
if __name__=='__main__':
    with db() as c:
        count,total=c.execute('SELECT COUNT(*),COALESCE(SUM(requests),0) FROM users').fetchone()
    print('Local accounts:',count,'\nSuccessful AI requests:',total)
