/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  io.swagger.annotations.Api
 *  io.swagger.annotations.ApiOperation
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.http.ResponseEntity
 *  org.springframework.security.core.Authentication
 *  org.springframework.web.bind.annotation.GetMapping
 *  org.springframework.web.bind.annotation.PatchMapping
 *  org.springframework.web.bind.annotation.PathVariable
 *  org.springframework.web.bind.annotation.PostMapping
 *  org.springframework.web.bind.annotation.RequestBody
 *  org.springframework.web.bind.annotation.RequestMapping
 *  org.springframework.web.bind.annotation.RequestParam
 *  org.springframework.web.bind.annotation.RestController
 */
package com.ssafy.api.controller;

import com.ssafy.api.request.ConferenceCreatePostReq;
import com.ssafy.api.response.ConferenceRes;
import com.ssafy.api.service.ConferenceService;
import com.ssafy.api.service.UserService;
import com.ssafy.common.auth.SsafyUserDetails;
import com.ssafy.common.model.response.BaseResponseBody;
import com.ssafy.db.entity.User;
import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import java.util.List;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@Api(value="Conference API", tags={"Conference"})
@RestController
@RequestMapping(value={"/api/v1/conferences"})
public class ConferenceController {
    @Autowired
    ConferenceService conferenceService;
    @Autowired
    UserService userService;

    @GetMapping
    @ApiOperation(value="Conference list", notes="Return room list with optional search and sort.")
    public ResponseEntity<List<ConferenceRes>> getConferenceList(@RequestParam(required=false) String keyword, @RequestParam(defaultValue="latest") String sort) {
        return ResponseEntity.ok(this.conferenceService.getConferenceList(keyword, sort));
    }

    @GetMapping(value={"/{conferenceId}"})
    @ApiOperation(value="Conference detail", notes="Return room detail.")
    public ResponseEntity<?> getConferenceDetail(@PathVariable Long conferenceId) {
        ConferenceRes response = this.conferenceService.getConferenceDetail(conferenceId);
        if (response == null) {
            return ResponseEntity.status((int)404).body(BaseResponseBody.of(404, "\uc874\uc7ac\ud558\uc9c0 \uc54a\ub294 \ubc29\uc785\ub2c8\ub2e4."));
        }
        return ResponseEntity.ok(response);
    }

    @PostMapping
    @ApiOperation(value="Create conference", notes="Create and enter a new conference room.")
    public ResponseEntity<?> createConference(Authentication authentication, @RequestBody ConferenceCreatePostReq request) {
        User user = this.authenticatedUser(authentication);
        ConferenceRes response = this.conferenceService.createConference(request, user);
        if (response == null) {
            return ResponseEntity.badRequest().body(BaseResponseBody.of(400, "\ud68c\uc758 \uc81c\ubaa9\uc744 \uc785\ub825\ud574\uc8fc\uc138\uc694."));
        }
        return ResponseEntity.status((int)201).body(response);
    }

    @PostMapping(value={"/{conferenceId}/participants"})
    @ApiOperation(value="Join conference", notes="Join an active conference room.")
    public ResponseEntity<?> joinConference(Authentication authentication, @PathVariable Long conferenceId) {
        if (!this.conferenceService.joinConference(conferenceId, this.authenticatedUser(authentication))) {
            return ResponseEntity.status((int)409).body(BaseResponseBody.of(409, "\ucc38\uc5ec\ud560 \uc218 \uc5c6\ub294 \ud68c\uc758\uc785\ub2c8\ub2e4."));
        }
        return ResponseEntity.ok(BaseResponseBody.of(200, "Success"));
    }

    @PatchMapping(value={"/{conferenceId}/leave"})
    @ApiOperation(value="Leave conference", notes="Leave a conference room.")
    public ResponseEntity<?> leaveConference(Authentication authentication, @PathVariable Long conferenceId) {
        this.conferenceService.leaveConference(conferenceId, this.authenticatedUser(authentication));
        return ResponseEntity.ok(BaseResponseBody.of(200, "Success"));
    }

    @PatchMapping(value={"/{conferenceId}/end"})
    @ApiOperation(value="End conference", notes="End a conference room as its owner.")
    public ResponseEntity<?> endConference(Authentication authentication, @PathVariable Long conferenceId) {
        if (!this.conferenceService.endConference(conferenceId, this.authenticatedUser(authentication))) {
            return ResponseEntity.status((int)403).body(BaseResponseBody.of(403, "\ubc29\uc7a5\ub9cc \ud68c\uc758\ub97c \uc885\ub8cc\ud560 \uc218 \uc788\uc2b5\ub2c8\ub2e4."));
        }
        return ResponseEntity.ok(BaseResponseBody.of(200, "Success"));
    }

    private User authenticatedUser(Authentication authentication) {
        SsafyUserDetails details = (SsafyUserDetails)authentication.getDetails();
        return this.userService.getUserByUserId(details.getUsername());
    }
}

