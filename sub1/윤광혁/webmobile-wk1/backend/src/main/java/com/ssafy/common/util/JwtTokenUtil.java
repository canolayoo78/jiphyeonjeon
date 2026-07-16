/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  com.auth0.jwt.JWT
 *  com.auth0.jwt.JWTVerifier
 *  com.auth0.jwt.algorithms.Algorithm
 *  com.auth0.jwt.exceptions.AlgorithmMismatchException
 *  com.auth0.jwt.exceptions.InvalidClaimException
 *  com.auth0.jwt.exceptions.JWTCreationException
 *  com.auth0.jwt.exceptions.JWTDecodeException
 *  com.auth0.jwt.exceptions.JWTVerificationException
 *  com.auth0.jwt.exceptions.SignatureGenerationException
 *  com.auth0.jwt.exceptions.SignatureVerificationException
 *  com.auth0.jwt.exceptions.TokenExpiredException
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.beans.factory.annotation.Value
 *  org.springframework.stereotype.Component
 */
package com.ssafy.common.util;

import com.auth0.jwt.JWT;
import com.auth0.jwt.JWTVerifier;
import com.auth0.jwt.algorithms.Algorithm;
import com.auth0.jwt.exceptions.AlgorithmMismatchException;
import com.auth0.jwt.exceptions.InvalidClaimException;
import com.auth0.jwt.exceptions.JWTCreationException;
import com.auth0.jwt.exceptions.JWTDecodeException;
import com.auth0.jwt.exceptions.JWTVerificationException;
import com.auth0.jwt.exceptions.SignatureGenerationException;
import com.auth0.jwt.exceptions.SignatureVerificationException;
import com.auth0.jwt.exceptions.TokenExpiredException;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.Date;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
public class JwtTokenUtil {
    private static String secretKey;
    private static Integer expirationTime;
    public static final String TOKEN_PREFIX = "Bearer ";
    public static final String HEADER_STRING = "Authorization";
    public static final String ISSUER = "ssafy.com";

    @Autowired
    public JwtTokenUtil(@Value(value="${jwt.secret}") String secretKey, @Value(value="${jwt.expiration}") Integer expirationTime) {
        JwtTokenUtil.secretKey = secretKey;
        JwtTokenUtil.expirationTime = expirationTime;
    }

    public void setExpirationTime() {
    }

    public static JWTVerifier getVerifier() {
        return JWT.require((Algorithm)Algorithm.HMAC512((byte[])secretKey.getBytes())).withIssuer(new String[]{ISSUER}).build();
    }

    public static String getToken(String userId) {
        Date expires = JwtTokenUtil.getTokenExpiration(expirationTime);
        return JWT.create().withSubject(userId).withExpiresAt(expires).withIssuer(ISSUER).withIssuedAt(Date.from(LocalDateTime.now().atZone(ZoneId.systemDefault()).toInstant())).sign(Algorithm.HMAC512((byte[])secretKey.getBytes()));
    }

    public static String getToken(Instant expires, String userId) {
        return JWT.create().withSubject(userId).withExpiresAt(Date.from(expires)).withIssuer(ISSUER).withIssuedAt(Date.from(LocalDateTime.now().atZone(ZoneId.systemDefault()).toInstant())).sign(Algorithm.HMAC512((byte[])secretKey.getBytes()));
    }

    public static Date getTokenExpiration(int expirationTime) {
        Date now = new Date();
        return new Date(now.getTime() + (long)expirationTime);
    }

    public static void handleError(String token) {
        JWTVerifier verifier = JWT.require((Algorithm)Algorithm.HMAC512((byte[])secretKey.getBytes())).withIssuer(new String[]{ISSUER}).build();
        try {
            verifier.verify(token.replace(TOKEN_PREFIX, ""));
        }
        catch (AlgorithmMismatchException ex) {
            throw ex;
        }
        catch (InvalidClaimException ex) {
            throw ex;
        }
        catch (SignatureGenerationException ex) {
            throw ex;
        }
        catch (SignatureVerificationException ex) {
            throw ex;
        }
        catch (TokenExpiredException ex) {
            throw ex;
        }
        catch (JWTCreationException ex) {
            throw ex;
        }
        catch (JWTDecodeException ex) {
            throw ex;
        }
        catch (JWTVerificationException ex) {
            throw ex;
        }
        catch (Exception ex) {
            throw ex;
        }
    }

    public static void handleError(JWTVerifier verifier, String token) {
        try {
            verifier.verify(token.replace(TOKEN_PREFIX, ""));
        }
        catch (AlgorithmMismatchException ex) {
            throw ex;
        }
        catch (InvalidClaimException ex) {
            throw ex;
        }
        catch (SignatureGenerationException ex) {
            throw ex;
        }
        catch (SignatureVerificationException ex) {
            throw ex;
        }
        catch (TokenExpiredException ex) {
            throw ex;
        }
        catch (JWTCreationException ex) {
            throw ex;
        }
        catch (JWTDecodeException ex) {
            throw ex;
        }
        catch (JWTVerificationException ex) {
            throw ex;
        }
        catch (Exception ex) {
            throw ex;
        }
    }
}

