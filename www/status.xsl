<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
<xsl:template match="/">
<html>
<head>
    <title>Prometheus Server Status</title>
    <style>
        body { 
            font-family: Arial, sans-serif; 
            margin: 20px; 
            background: #f0f0f0;
        }
        .container {
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            max-width: 1200px;
            margin: 0 auto;
        }
        .header {
            background: #2c3e50;
            color: white;
            padding: 20px;
            border-radius: 5px;
            text-align: center;
            margin-bottom: 20px;
        }
        .stats {
            display: flex;
            gap: 15px;
            margin: 20px 0;
            flex-wrap: wrap;
        }
        .stat-card {
            background: #ecf0f1;
            padding: 15px;
            border-radius: 5px;
            flex: 1;
            text-align: center;
            min-width: 150px;
        }
        .game {
            background: #34495e;
            color: white;
            padding: 15px;
            margin: 15px 0;
            border-radius: 5px;
        }
        .group {
            background: #7f8c8d;
            color: white;
            padding: 10px;
            margin: 10px 0 10px 20px;
            border-radius: 5px;
        }
        .user {
            background: #bdc3c7;
            padding: 8px;
            margin: 5px 0 5px 40px;
            border-radius: 3px;
        }
        .online { color: #27ae60; font-weight: bold; }
        .offline { color: #e74c3c; }
        .no-data {
            text-align: center;
            padding: 40px;
            color: #7f8c8d;
            font-size: 18px;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🎮 Prometheus PSP Server</h1>
            <div class="online">🟢 SERVER ONLINE</div>
        </div>
        
        <div class="stats">
            <div class="stat-card">
                <h3>Total Players</h3>
                <p style="font-size: 24px; font-weight: bold; color: #2980b9;">
                    <xsl:value-of select="prometheus/@usercount"/>
                </p>
            </div>
            <div class="stat-card">
                <h3>Active Games</h3>
                <p style="font-size: 24px; font-weight: bold; color: #27ae60;">
                    <xsl:value-of select="count(prometheus/game)"/>
                </p>
            </div>
            <div class="stat-card">
                <h3>Total Groups</h3>
                <p style="font-size: 24px; font-weight: bold; color: #e67e22;">
                    <xsl:value-of select="count(prometheus/game/group)"/>
                </p>
            </div>
        </div>

        <xsl:choose>
            <xsl:when test="prometheus/@usercount > 0">
                <xsl:for-each select="prometheus/game">
                    <div class="game">
                        <h2>🎯 Game: <xsl:value-of select="@name"/></h2>
                        <p>Players: <xsl:value-of select="@usercount"/> | Groups: <xsl:value-of select="count(group)"/></p>
                        
                        <xsl:for-each select="group">
                            <div class="group">
                                <h3>👥 Group: <xsl:value-of select="@name"/></h3>
                                <p>Members: <xsl:value-of select="@usercount"/></p>
                                
                                <xsl:for-each select="user">
                                    <div class="user">
                                        👤 <xsl:value-of select="."/>
                                    </div>
                                </xsl:for-each>
                            </div>
                        </xsl:for-each>
                    </div>
                </xsl:for-each>
            </xsl:when>
            <xsl:otherwise>
                <div class="no-data">
                    <h2>😴 No Active Players</h2>
                    <p>Waiting for PSP players to connect...</p>
                    <p>Server Port: 27312</p>
                </div>
            </xsl:otherwise>
        </xsl:choose>

        <div style="margin-top: 30px; text-align: center; color: #95a5a6; font-size: 12px;">
            Last updated: <script>document.write(new Date().toLocaleString());</script>
        </div>
    </div>
</body>
</html>
</xsl:template>
</xsl:stylesheet>