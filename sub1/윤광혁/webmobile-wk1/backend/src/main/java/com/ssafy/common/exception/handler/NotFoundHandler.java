/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  org.springframework.beans.factory.annotation.Value
 *  org.springframework.core.io.ClassPathResource
 *  org.springframework.http.HttpStatus
 *  org.springframework.http.MediaType
 *  org.springframework.http.ResponseEntity
 *  org.springframework.util.StreamUtils
 *  org.springframework.web.bind.annotation.ControllerAdvice
 *  org.springframework.web.bind.annotation.ExceptionHandler
 *  org.springframework.web.servlet.NoHandlerFoundException
 */
package com.ssafy.common.exception.handler;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.Charset;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.util.StreamUtils;
import org.springframework.web.bind.annotation.ControllerAdvice;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.servlet.NoHandlerFoundException;

@ControllerAdvice
public class NotFoundHandler {
    @Value(value="${spa.default-file}")
    String defaultFile;

    @ExceptionHandler(value={NoHandlerFoundException.class})
    public ResponseEntity<String> renderDefaultPage(NoHandlerFoundException ex) {
        String url = ex.getRequestURL();
        if (url.startsWith("/api/")) {
            return ResponseEntity.notFound().build();
        }
        if (url.startsWith("/assets/") || url.startsWith("/css/") || url.startsWith("/js/") || url.startsWith("/img/") || url.startsWith("/fonts/") || url.startsWith("/icons/") || url.startsWith("/resources/") || url.startsWith("/dist/") || url.startsWith("/upload/") || url.startsWith("/swagger") || url.startsWith("/actuator") || url.startsWith("/webjars/") || url.equals("/favicon.ico")) {
            return ResponseEntity.notFound().build();
        }
        try {
            ClassPathResource classPathResource = new ClassPathResource(this.defaultFile);
            InputStream inputStream = classPathResource.getInputStream();
            String body = StreamUtils.copyToString((InputStream)inputStream, (Charset)Charset.defaultCharset());
            return ResponseEntity.ok().contentType(MediaType.TEXT_HTML).body(body);
        }
        catch (IOException e) {
            e.printStackTrace();
            return ResponseEntity.status((HttpStatus)HttpStatus.INTERNAL_SERVER_ERROR).body("There was an error completing the action.");
        }
    }
}

