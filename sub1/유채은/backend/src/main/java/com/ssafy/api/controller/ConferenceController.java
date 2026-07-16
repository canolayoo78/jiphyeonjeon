package com.ssafy.api.controller;

import java.util.List;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.api.response.ConferenceRes;
import com.ssafy.api.service.ConferenceService;
import com.ssafy.common.model.response.BaseResponseBody;

import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;

@Api(value = "Conference API", tags = {"Conference"})
@RestController
@RequestMapping("/api/v1/conferences")
public class ConferenceController {
    @Autowired
    ConferenceService conferenceService;

    @GetMapping
    @ApiOperation(value = "Conference list", notes = "Return room list with optional search and sort.")
    public ResponseEntity<List<ConferenceRes>> getConferenceList(
            @RequestParam(required = false) String keyword,
            @RequestParam(defaultValue = "latest") String sort) {
        return ResponseEntity.ok(conferenceService.getConferenceList(keyword, sort));
    }

    @GetMapping("/{conferenceId}")
    @ApiOperation(value = "Conference detail", notes = "Return room detail.")
    public ResponseEntity<?> getConferenceDetail(@PathVariable Long conferenceId) {
        ConferenceRes response = conferenceService.getConferenceDetail(conferenceId);
        if (response == null) {
            return ResponseEntity.status(404).body(BaseResponseBody.of(404, "존재하지 않는 방입니다."));
        }
        return ResponseEntity.ok(response);
    }
}
